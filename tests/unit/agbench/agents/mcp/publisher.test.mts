import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, mkdir, readFile, readdir, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import { createArtifactPublisher } from "../../../../../agents/lc/mcp/publisher.mjs";

const root = fileURLToPath(new URL("../../../../../", import.meta.url));
const sdk = createRequire(join(root, "agents/lc/mcp/package.json"));
const { Client } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/index.js")).href);
const { StdioClientTransport } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/stdio.js")).href);
const text = (result: any) => result.content.filter((block: any) => block.type === "text").map((block: any) => block.text).join("\n");

async function fixture(t: any) {
  const directory = await mkdtemp(join(tmpdir(), "agbench-lc-publisher-test-"));
  const workspace = join(directory, "workspace");
  const storage = join(directory, "storage");
  await Promise.all([mkdir(workspace), mkdir(storage)]);
  const previous = process.env.TMPDIR;
  process.env.TMPDIR = storage;
  t.after(async () => {
    if (previous === undefined) delete process.env.TMPDIR;
    else process.env.TMPDIR = previous;
    await rm(directory, { recursive: true, force: true });
  });
  return { directory, workspace, storage, publisher: createArtifactPublisher(workspace) };
}

const publish = async (publisher: any, files: any[], signal?: AbortSignal) =>
  JSON.parse(text(await publisher.execute("test-publication", { files }, signal))).artifacts;

test("LC publisher preserves UTF-8 bytes and hashes without changing task outputs or symlinks", async t => {
  const { directory, workspace, storage, publisher } = await fixture(t);
  const target = join(directory, "original.txt");
  await writeFile(target, "original bytes\n");
  await symlink(target, join(workspace, "fix.patch"));
  const content = "candidate patch\n\u03bb\ud83d\ude80\n";
  const [artifact] = await publish(publisher, [{ name: "fix.patch", content }]);
  assert.equal(artifact.name, "fix.patch");
  assert.equal(dirname(dirname(artifact.path)), storage);
  assert.equal(artifact.bytes, Buffer.byteLength(content, "utf8"));
  assert.equal(artifact.sha256, createHash("sha256").update(content).digest("hex"));
  assert.equal(await readFile(artifact.path, "utf8"), content);
  assert.equal(await readFile(target, "utf8"), "original bytes\n");
  assert.deepEqual(await readdir(workspace), ["fix.patch"]);
  const [second] = await publish(publisher, [{ name: "fix.patch", content: "second version" }]);
  assert.notEqual(second.path, artifact.path);
  assert.equal(await readFile(artifact.path, "utf8"), content);
});

test("LC publisher rejects invalid names, duplicates, malformed text before writing", async t => {
  const { publisher, storage } = await fixture(t);
  for (const name of ["", ".", "..", ".hidden", "../escape", "/absolute", "a/b", "a\\b", "a\u0000b"]) {
    await assert.rejects(publish(publisher, [{ name, content: "text" }]), /safe ASCII basename/);
  }
  await assert.rejects(publish(publisher, []), /at least one/);
  await assert.rejects(publish(publisher, [{ name: "same", content: "a" }, { name: "same", content: "b" }]), /Duplicate/);
  await assert.rejects(publish(publisher, [{ name: "bad", content: "\ud800" }]), /well-formed UTF-8/);
  await assert.rejects(publisher.execute("test", { files: [{ name: "a", content: "", path: "/output.txt" }] }), /only name and content/);
  await assert.rejects(publisher.execute("test", { files: [{ name: "a", content: "" }], directory: "/workspace" }), /only files/);
  assert.deepEqual(await readdir(storage), []);
});

test("LC publisher removes a partially written publication when cancellation interrupts the next file", async t => {
  const { publisher, storage } = await fixture(t);
  const controller = new AbortController();
  const throwIfAborted = controller.signal.throwIfAborted.bind(controller.signal);
  let checks = 0;
  controller.signal.throwIfAborted = () => {
    if (++checks === 3) controller.abort(new Error("Publication cancelled after first file"));
    throwIfAborted();
  };
  await assert.rejects(publish(publisher, [{ name: "first", content: "one" }, { name: "second", content: "two" }], controller.signal), /cancelled after first file/);
  assert.equal(checks, 3);
  assert.deepEqual(await readdir(storage), []);
});

test("LC publisher rejects a temporary directory resolving inside the task workspace", async t => {
  const { directory, workspace, publisher } = await fixture(t);
  const link = join(directory, "temp-link");
  await symlink(workspace, link);
  process.env.TMPDIR = link;
  await assert.rejects(publish(publisher, [{ name: "proposal", content: "text" }]), /outside the task workspace/);
  assert.deepEqual(await readdir(workspace), []);
});

test("LC MCP publications survive disconnect and can be read through a new server instance", async t => {
  const { workspace, storage } = await fixture(t);
  const source = join(root, "agents/lc/mcp/server.mjs");
  async function connect() {
    const client = new Client({ name: "agbench-lc-publisher-test", version: "0.1.0" });
    const transport = new StdioClientTransport({
      command: process.execPath, args: [source], cwd: workspace,
      env: { ...process.env, AGBENCH_WORKSPACE_ROOT: workspace, TMPDIR: storage, PI_OFFLINE: "1" }, stderr: "pipe",
    });
    await client.connect(transport);
    return client;
  }
  const first = await connect();
  let path: string;
  try {
    const result = await first.callTool({ name: "publish_help_artifacts", arguments: { files: [{ name: "fix.patch", content: "exact published bytes\n" }] } });
    assert.notEqual(result.isError, true, text(result));
    path = JSON.parse(text(result)).artifacts[0].path;
  } finally { await first.close(); }
  const second = await connect();
  try {
    assert.equal(text(await second.callTool({ name: "read", arguments: { path } })), "exact published bytes\n");
    assert.deepEqual(await readdir(workspace), []);
  } finally { await second.close(); }
});


test("LC publisher accepts artifacts beyond former quotas and preserves exact receipts", async t => {
  const { publisher } = await fixture(t);
  const files = Array.from({ length: 17 }, (_, i) => ({
    name: i === 0 ? "a".repeat(129) : `part-${i}`,
    content: i < 4 ? "x".repeat(1048577) : "small",
  }));
  const artifacts = await publish(publisher, files);
  assert.equal(artifacts.length, files.length);
  for (const [i, artifact] of artifacts.entries()) {
    assert.equal(artifact.bytes, Buffer.byteLength(files[i].content));
    assert.equal(artifact.sha256, createHash("sha256").update(files[i].content).digest("hex"));
    assert.equal(await readFile(artifact.path, "utf8"), files[i].content);
  }
});
