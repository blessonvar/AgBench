import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { chmod, mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";

const root = fileURLToPath(new URL("../../../../", import.meta.url));
const sdk = createRequire(join(root, "agents/cl/mcp/package.json"));
const { Client } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/index.js")).href);
const { StdioClientTransport } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/stdio.js")).href);
const text = (result: any) => result.content.filter((block: any) => block.type === "text").map((block: any) => block.text).join("\n");
function docker(args: string[]) {
  const result = spawnSync("docker", args, { encoding: "utf8", timeout: 120_000, maxBuffer: 4 * 1024 * 1024 });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stderr);
  return result.stdout.trim();
}

test("CL MCP bundle executes all tools offline on Ubuntu 22.04 without task Node/rg/fd", { timeout: 120_000 }, async t => {
  const directory = await mkdtemp(join(tmpdir(), "agbench-portable-mcp-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const image = process.env.AGBENCH_MCP_BUNDLE_IMAGE ?? "agbench/cl-mcp:dev";
  const taskImage = process.env.AGBENCH_MCP_TASK_IMAGE ?? "ubuntu:22.04";
  const container = docker(["create", image, "/opt/agbench/mcp/bin/serve"]);
  try { docker(["cp", `${container}:/opt/agbench/mcp`, join(directory, "bundle")]); }
  finally { docker(["rm", container]); }
  assert.equal(await readFile(join(directory, "bundle/server.mjs"), "utf8"), await readFile(join(root, "agents/cl/mcp/server.mjs"), "utf8"));
  const workspace = join(directory, "workspace");
  await mkdir(workspace);
  await chmod(directory, 0o755);
  await chmod(workspace, 0o777);
  await writeFile(join(workspace, "input.txt"), "alpha\nbeta\n");
  await writeFile(join(workspace, "pixel.png"), Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==", "base64"));
  const baseArgs = ["run", "--rm", "--network", "none", "--user", "65534:65534",
    "--mount", `type=bind,source=${directory}/bundle,target=/opt/agbench/mcp,readonly`,
    "--mount", `type=bind,source=${workspace},target=/workspace`, "--workdir", "/workspace"];
  assert.equal(docker([...baseArgs, taskImage, "sh", "-c", "! command -v node && ! command -v rg && ! command -v fd"]), "");
  const client = new Client({ name: "agbench-bundle-test", version: "0.1.0" });
  const transport = new StdioClientTransport({ command: "docker", args: [...baseArgs, "-i", "--env", "AGBENCH_WORKSPACE_ROOT=/workspace", taskImage, "/opt/agbench/mcp/bin/serve"], stderr: "pipe" });
  await client.connect(transport);
  async function call(name: string, args: object) {
    const result = await client.callTool({ name, arguments: args });
    assert.notEqual(result.isError, true, `${name}: ${text(result)}`);
    return result;
  }
  try {
    assert.deepEqual((await client.listTools()).tools.map((tool: any) => tool.name).sort(), ["bash", "edit", "find", "grep", "ls", "read", "write"]);
    assert.equal(text(await call("read", { path: "input.txt" })), "alpha\nbeta\n");
    assert.match(text(await call("ls", { path: "." })), /input\.txt/);
    assert.match(text(await call("find", { pattern: "*.txt", path: "." })), /input\.txt/);
    assert.match(text(await call("grep", { pattern: "beta", path: "input.txt" })), /beta/);
    await call("write", { path: "output.txt", content: "before\n" });
    await call("edit", { path: "output.txt", edits: [{ oldText: "before", newText: "after" }] });
    assert.equal(text(await call("bash", { command: "pwd; cat output.txt" })), "/workspace\nafter\n");
    const imageRead = await call("read", { path: "pixel.png" });
    assert.ok(imageRead.content.some((block: any) => block.type === "image"));
    const denied = await client.callTool({ name: "write", arguments: { path: "/opt/agbench/mcp/injected.txt", content: "no" } });
    assert.equal(denied.isError, true);
  } finally { await client.close(); }
  assert.equal(await readFile(join(workspace, "output.txt"), "utf8"), "after\n");
});
