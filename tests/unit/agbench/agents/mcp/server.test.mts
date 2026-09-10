import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";

const root = fileURLToPath(new URL("../../../../../", import.meta.url));
const sdk = createRequire(join(root, "agents/sl/mcp/package.json"));
const { Client } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/index.js")).href);
const { StdioClientTransport } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/stdio.js")).href);
const expected = ["bash", "edit", "find", "grep", "ls", "read", "write"];
const text = (result: any) => result.content.filter((block: any) => block.type === "text").map((block: any) => block.text).join("\n");

async function workspace(t: any) {
  const directory = await mkdtemp(join(tmpdir(), "agbench-architecture-mcp-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  return directory;
}

for (const architecture of ["sl", "sc", "cl", "lc"]) {
  const source = join(root, "agents", architecture, "mcp/server.mjs");
  const inventory = architecture === "lc" ? [...expected, "publish_help_artifacts"].sort() : expected;
  const server = await import(pathToFileURL(source).href);

  test(`${architecture}: preserves the seven Pi tool schemas`, () => {
    const tools = server.listMcpTools(server.createPiToolRegistry("/workspace"));
    assert.deepEqual(tools.map((tool: any) => tool.name).sort(), inventory);
    assert.deepEqual(tools.find((tool: any) => tool.name === "edit").inputSchema.required, ["path", "edits"]);
    assert.deepEqual(tools.find((tool: any) => tool.name === "read").inputSchema.required, ["path"]);
    assert.deepEqual(tools.find((tool: any) => tool.name === "find").inputSchema.required, ["pattern"]);
  });

  test(`${architecture}: read preserves text, ranges and absolute task paths`, async t => {
    const directory = await workspace(t);
    const cwd = join(directory, "work");
    await mkdir(cwd);
    await writeFile(join(directory, "input.txt"), "outside cwd, inside task\n");
    await writeFile(join(cwd, "input.txt"), "first\nsecond\nthird\n");
    const registry = server.createPiToolRegistry(cwd);
    assert.equal(text(await server.callPiTool(registry, "read", { path: "input.txt" })), "first\nsecond\nthird\n");
    assert.match(text(await server.callPiTool(registry, "read", { path: "input.txt", offset: 2, limit: 1 })), /^second\n/);
    assert.equal(text(await server.callPiTool(registry, "read", { path: join(directory, "input.txt") })), "outside cwd, inside task\n");
    assert.equal((await server.callPiTool(registry, "read", { path: "missing.txt" })).isError, true);
  });

  test(`${architecture}: read truncates large text and preserves image content`, async t => {
    const cwd = await workspace(t);
    const registry = server.createPiToolRegistry(cwd);
    await writeFile(join(cwd, "large.txt"), Array.from({ length: 3000 }, (_, index) => `line-${index + 1}`).join("\n"));
    const large = text(await server.callPiTool(registry, "read", { path: "large.txt" }));
    assert.match(large, /line-2000/);
    assert.doesNotMatch(large, /line-2001/);
    assert.match(large, /2001/);
    await writeFile(join(cwd, "pixel.png"), Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==", "base64"));
    const result = await server.callPiTool(registry, "read", { path: "pixel.png" });
    assert.notEqual(result.isError, true, text(result));
    const image = result.content.find((block: any) => block.type === "image");
    assert.equal(image.mimeType, "image/png");
    assert.ok(image.data.length > 0);
  });

  test(`${architecture}: write, edit, bash and ls share the task working directory`, async t => {
    const cwd = await workspace(t);
    const registry = server.createPiToolRegistry(cwd);
    assert.notEqual((await server.callPiTool(registry, "write", { path: "result.txt", content: "before\n" })).isError, true);
    assert.notEqual((await server.callPiTool(registry, "edit", { path: "result.txt", edits: [{ oldText: "before", newText: "after" }] })).isError, true);
    assert.equal(await readFile(join(cwd, "result.txt"), "utf8"), "after\n");
    assert.equal(text(await server.callPiTool(registry, "bash", { command: "pwd" })).trim(), cwd);
    assert.match(text(await server.callPiTool(registry, "ls", { path: "." })), /result\.txt/);
  });

  test(`${architecture}: reports unknown tools and propagates cancellation`, async t => {
    const registry = server.createPiToolRegistry(await workspace(t));
    const unknown = await server.callPiTool(registry, "unknown", {});
    assert.equal(unknown.isError, true);
    assert.match(text(unknown), /Unknown tool/);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 100);
    try {
      const aborted = await server.callPiTool(registry, "bash", { command: "sleep 30" }, controller.signal);
      assert.equal(aborted.isError, true);
      assert.match(text(aborted), /abort/i);
    } finally { clearTimeout(timer); }
  });

  test(`${architecture}: serves its inventory and read through MCP stdio`, async t => {
    const cwd = await workspace(t);
    await writeFile(join(cwd, "hello.md"), "hello from task\n");
    const client = new Client({ name: "agbench-mcp-test", version: "0.1.0" });
    const transport = new StdioClientTransport({
      command: process.execPath, args: [source], cwd,
      env: { ...process.env, AGBENCH_WORKSPACE_ROOT: cwd, PI_OFFLINE: "1" },
      stderr: "pipe",
    });
    await client.connect(transport);
    try {
      assert.deepEqual((await client.listTools()).tools.map((tool: any) => tool.name).sort(), inventory);
      const result = await client.callTool({ name: "read", arguments: { path: "hello.md" } });
      assert.equal(text(result), "hello from task\n");
    } finally { await client.close(); }
  });
}
