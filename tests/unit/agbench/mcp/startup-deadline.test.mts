import assert from "node:assert/strict";
import test from "node:test";
// Mock the ESM SDK loaded by the adapter, not the separate CJS conditional export.
import { Client } from "../../../../runtime/pi/mcp-adapter/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js";

import { consumeStartupDeadline, startupRequestOptions } from
	"../../../../runtime/pi/mcp-adapter/src/startup-deadline.js";
import { connectMcpNode, discoverMcpNodeTools } from "../../../../runtime/pi/mcp-adapter/src/mcp-client.js";

const gateway = { transport: "unix" as const, socket: "/unused", token: "fixture" };
const node = { id: "workspace", description: "fixture" };

test("consumes root deadline and gives later subagents a fresh standalone budget", (t) => {
	const original = process.env.AGBENCH_PI_STARTUP_DEADLINE_NS;
	t.after(() => {
		if (original === undefined) delete process.env.AGBENCH_PI_STARTUP_DEADLINE_NS;
		else process.env.AGBENCH_PI_STARTUP_DEADLINE_NS = original;
	});
	t.mock.method(process.hrtime, "bigint", () => 10_000_000_000n);
	process.env.AGBENCH_PI_STARTUP_DEADLINE_NS = "90000000000";
	assert.equal(consumeStartupDeadline(), 90_000_000_000n);
	assert.equal(process.env.AGBENCH_PI_STARTUP_DEADLINE_NS, undefined);
	assert.equal(consumeStartupDeadline(), 130_000_000_000n);
	process.env.AGBENCH_PI_STARTUP_DEADLINE_NS = "bad";
	assert.throws(consumeStartupDeadline, /Invalid Pi startup deadline/);
});

test("expired deadline prevents another request", (t) => {
	t.mock.method(process.hrtime, "bigint", () => 100n);
	assert.throws(() => startupRequestOptions(100n), /deadline exceeded/);
	assert.throws(() => startupRequestOptions(99n), /deadline exceeded/);
});

test("execution connections do not reuse startup budget", async (t) => {
	let received: unknown = "not called";
	t.mock.method(Client.prototype, "connect", async (_transport: unknown, options: unknown) => {
		received = options;
	});
	t.mock.method(Client.prototype, "close", async () => {});
	const connection = await connectMcpNode(gateway, node);
	assert.equal(received, undefined);
	await connection.client.close();
});

test("MCP initialize and all tool pages share one diminishing budget", async (t) => {
	let now = 0n;
	t.mock.method(process.hrtime, "bigint", () => now);
	const timeouts: number[] = [];
	let page = 0;
	let closed = false;
	t.mock.method(Client.prototype, "connect", async (_transport: unknown, options: { timeout: number }) => {
		timeouts.push(options.timeout);
		now += 20_000_000_000n;
	});
	t.mock.method(Client.prototype, "listTools", async (_params: unknown, options: { timeout: number }) => {
		timeouts.push(options.timeout);
		now += 15_000_000_000n;
		return { tools: [], nextCursor: page++ === 0 ? "page2" : undefined };
	});
	t.mock.method(Client.prototype, "close", async () => { closed = true; });
	assert.deepEqual(await discoverMcpNodeTools(gateway, node, 120_000_000_000n), []);
	assert.deepEqual(timeouts, [120000, 100000, 85000]);
	assert.equal(closed, true);
});

test("exhaustion during initialize closes connection without sending listTools", async (t) => {
	let now = 0n;
	let closed = false;
	t.mock.method(process.hrtime, "bigint", () => now);
	t.mock.method(Client.prototype, "connect", async () => { now = 120_000_000_000n; });
	const list = t.mock.method(Client.prototype, "listTools", async () => ({ tools: [] }));
	t.mock.method(Client.prototype, "close", async () => { closed = true; });
	await assert.rejects(discoverMcpNodeTools(gateway, node, 120_000_000_000n), /deadline exceeded/);
	assert.equal(list.mock.callCount(), 0);
	assert.equal(closed, true);
});
