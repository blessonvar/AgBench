import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmod, mkdtemp, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";

const root = fileURLToPath(new URL("../../../../", import.meta.url));
const sdk = createRequire(join(root, "agents/lc/mcp/package.json"));
const { Client } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/index.js")).href);
const { StdioClientTransport } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/stdio.js")).href);
const text = (result: any) => result.content.filter((block: any) => block.type === "text").map((block: any) => block.text).join("\n");
function docker(args: string[]) {
  const result = spawnSync("docker", args, { encoding: "utf8", timeout: 120_000, maxBuffer: 4 * 1024 * 1024 });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stderr);
  return result.stdout.trim();
}

test("LC MCP publishes task-container artifacts that survive MCP reconnect without changing task outputs", { timeout: 120_000 }, async t => {
  const directory = await mkdtemp(join(tmpdir(), "agbench-lc-container-artifacts-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const image = process.env.AGBENCH_LC_MCP_BUNDLE_IMAGE ?? "agbench/lc-mcp:dev";
  const imageContainer = docker(["create", image, "/opt/agbench/mcp/bin/serve"]);
  try { docker(["cp", `${imageContainer}:/opt/agbench/mcp`, join(directory, "bundle")]); }
  finally { docker(["rm", imageContainer]); }
  for (const file of ["server.mjs", "publisher.mjs"]) {
    assert.equal(await readFile(join(directory, "bundle", file), "utf8"), await readFile(join(root, "agents/lc/mcp", file), "utf8"));
  }
  const workspace = join(directory, "workspace");
  await mkdir(workspace);
  await chmod(directory, 0o755);
  await chmod(workspace, 0o777);
  await writeFile(join(workspace, "output.txt"), "unchanged task output\n");
  const task = docker(["run", "--detach", "--network", "none", "--user", "65534:65534",
    "--mount", `type=bind,source=${directory}/bundle,target=/opt/agbench/mcp,readonly`,
    "--mount", `type=bind,source=${workspace},target=/workspace`, "--workdir", "/workspace",
    process.env.AGBENCH_MCP_TASK_IMAGE ?? "ubuntu:22.04", "sleep", "infinity"]);
  t.after(() => { docker(["rm", "--force", task]); });
  async function connect() {
    const client = new Client({ name: "agbench-lc-container-artifact-test", version: "0.1.0" });
    await client.connect(new StdioClientTransport({ command: "docker", args: ["exec", "-i", "--env", "AGBENCH_WORKSPACE_ROOT=/workspace", task, "/opt/agbench/mcp/bin/serve"], stderr: "pipe" }));
    return client;
  }
  const first = await connect();
  const content = "candidate proposal\n\u03bb\ud83d\ude80\n";
  let artifact: any;
  try {
    assert.deepEqual((await first.listTools()).tools.map((tool: any) => tool.name).sort(), ["bash", "edit", "find", "grep", "ls", "publish_help_artifacts", "read", "write"]);
    const result = await first.callTool({ name: "publish_help_artifacts", arguments: { files: [{ name: "output.txt", content }] } });
    assert.notEqual(result.isError, true, text(result));
    artifact = JSON.parse(text(result)).artifacts[0];
    assert.match(artifact.path, /^\/tmp\/agbench-lc-help-[^/]+\/output\.txt$/);
    assert.equal(artifact.bytes, Buffer.byteLength(content));
    assert.equal(artifact.sha256, createHash("sha256").update(content).digest("hex"));
    const denied = await first.callTool({ name: "publish_help_artifacts", arguments: { files: [{ name: "../output.txt", content: "invalid overwrite" }] } });
    assert.equal(denied.isError, true);
  } finally { await first.close(); }
  const second = await connect();
  try {
    assert.equal(text(await second.callTool({ name: "read", arguments: { path: artifact.path } })), content);
    assert.equal(text(await second.callTool({ name: "read", arguments: { path: "output.txt" } })), "unchanged task output\n");
    assert.equal(docker(["exec", task, "sh", "-c", "test ! -e /tests && test ! -e /logs/verifier"]), "");
  } finally { await second.close(); }
  assert.deepEqual(await readdir(workspace), ["output.txt"]);
  assert.equal(await readFile(join(workspace, "output.txt"), "utf8"), "unchanged task output\n");
});
