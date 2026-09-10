import assert from "node:assert/strict";
import test from "node:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Client } from "../../../../runtime/pi/mcp-adapter/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js";
import registerMcpTools from "../../../../runtime/pi/mcp-adapter/src/extension.js";
import { executionRequestOptions, mapToolContent } from
	"../../../../runtime/pi/mcp-adapter/src/tool-execution.js";

test("explicit bash timeout outlives execution and does not inherit SDK 60s", () => {
	assert.equal(executionRequestOptions("bash", { timeout: 90 }).timeout, 95000);
	assert.equal(executionRequestOptions("bash", { timeout: 600 }).timeout, 605000);
	assert.equal(executionRequestOptions("bash", {}).timeout, 7200000);
	assert.equal(executionRequestOptions("read", { timeout: 1 }).timeout, 7200000);
});

test("invalid timeout cannot overflow into a 1ms Node timer", () => {
	for (const timeout of [0, -1, NaN, Infinity, "600", 2147484]) {
		assert.throws(() => executionRequestOptions("bash", { timeout }), RangeError);
	}
});

test("forwards cancellation and rejects a pre-aborted call", () => {
	const controller = new AbortController();
	assert.equal(executionRequestOptions("bash", {}, controller.signal).signal, controller.signal);
	controller.abort();
	assert.throws(() => executionRequestOptions("bash", {}, controller.signal), /abort/i);
});

test("image capable models receive typed image, not base64 text", () => {
	const image = { type: "image" as const, data: Buffer.from("binary-payload").toString("base64"), mimeType: "image/png" };
	assert.deepEqual(mapToolContent([{ type: "text", text: "caption" }, image], true), {
		content: [{ type: "text", text: "caption" }, image], unsupportedTypes: [],
	});
});

test("text-only and unsupported modalities get explicit non-binary diagnostics", () => {
	const mapped = mapToolContent([
		{ type: "image", data: "cHJpdmF0ZQ==", mimeType: "image/png" },
		{ type: "audio", data: "cHJpdmF0ZQ==", mimeType: "audio/mpeg" },
	], false);
	assert.deepEqual(mapped.unsupportedTypes, ["image", "audio"]);
	assert.match(JSON.stringify(mapped), /not delivered/);
	assert.doesNotMatch(JSON.stringify(mapped), /cHJpdmF0ZQ==/);
});

test("registered adapter forwards execution options, routing and typed content", async (t) => {
	const directory = mkdtempSync(join(tmpdir(), "agbench-execution-"));
	const path = join(directory, "nodes.json");
	writeFileSync(path, JSON.stringify({ schema_version: 2, tools: ["bash"],
		gateway: { transport: "unix", socket: "/unused", token: "fixture" },
		nodes: [{ id: "workspace", description: "fixture" }] }));
	const previous = process.env.AGBENCH_MCP_NODES_FILE;
	process.env.AGBENCH_MCP_NODES_FILE = path;
	t.after(() => {
		if (previous === undefined) delete process.env.AGBENCH_MCP_NODES_FILE;
		else process.env.AGBENCH_MCP_NODES_FILE = previous;
		rmSync(directory, { recursive: true });
	});
	t.mock.method(Client.prototype, "connect", async () => {});
	t.mock.method(Client.prototype, "close", async () => {});
	t.mock.method(Client.prototype, "listTools", async () => ({ tools: [
		{ name: "bash", description: "test", inputSchema: { type: "object", properties: {} } },
	] }));
	const controller = new AbortController();
	t.mock.method(Client.prototype, "callTool", async (params: unknown, _schema: unknown,
		options: { timeout: number; signal?: AbortSignal }) => {
		assert.deepEqual(params, { name: "bash", arguments: { command: "test", timeout: 600 } });
		assert.equal(options.timeout, 605000);
		assert.equal(options.signal, controller.signal);
		return { content: [{ type: "image", data: "cHJpdmF0ZQ==", mimeType: "image/png" }] };
	});
	type FixtureTool = { execute: (id: string, params: Record<string, unknown>, signal: AbortSignal,
		update: undefined, ctx: { model: { input: string[] } }) => Promise<{
			details: { unsupportedContentTypes: string[] }; content: unknown;
		}> };
	const registered: FixtureTool[] = [];
	let shutdown: (() => Promise<void>) | undefined;
	await registerMcpTools({ registerTool: (value: FixtureTool) => { registered.push(value); },
		on: (_name: string, callback: () => Promise<void>) => { shutdown = callback; } } as never);
	t.after(async () => { await shutdown?.(); });
	const tool = registered[0];
	assert.ok(tool);
	const result = await tool.execute("call", { node: "workspace", command: "test", timeout: 600 },
		controller.signal, undefined, { model: { input: ["text"] } });
	assert.deepEqual(result.details.unsupportedContentTypes, ["image"]);
	assert.doesNotMatch(JSON.stringify(result), /cHJpdmF0ZQ==/);
	controller.abort();
	await assert.rejects(tool.execute("cancelled", { node: "workspace" },
		controller.signal, undefined, { model: { input: ["text"] } }), /abort/i);
});
