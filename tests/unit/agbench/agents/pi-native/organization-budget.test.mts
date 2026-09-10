import assert from "node:assert/strict";
import test from "node:test";
import registerSingleAgentBudget, { registerOrganizationBudget } from "../../../../../runtime/pi/extensions/organization-budget.ts";

test("omitted token limits keep counting beyond former thresholds without stopping execution", () => {
	const handlers = new Map<string, Function>();
	const budget = registerOrganizationBudget({ on: (name: string, fn: Function) => handlers.set(name, fn) } as any, "fixture", "", {});
	let aborts = 0;
	const ctx = { abort() { aborts++; } } as any;
	budget.account({ input: 300000, output: 9000 }, "local", ctx);
	budget.account({ input: 100000, output: 70000 }, "deepseek", ctx);
	handlers.get("before_provider_request")!({}, ctx);
	assert.equal(budget.snapshot().tokens, 479000);
	assert.equal(budget.snapshot().maxTokens, null);
	assert.equal(budget.snapshot().maxCloudTokens, null);
	assert.equal(budget.snapshot().stopReason, undefined);
	assert.equal(budget.signal.aborted, false);
	assert.equal(aborts, 0);
});

test("Single-Agent budget counts assistant usage once and blocks further execution", (t) => {
	t.mock.method(console, "error", () => {});
	const previous = process.env.PI_AGENT_MAX_TOKENS;
	process.env.PI_AGENT_MAX_TOKENS = "10";
	t.after(() => { if (previous === undefined) delete process.env.PI_AGENT_MAX_TOKENS; else process.env.PI_AGENT_MAX_TOKENS = previous; });
	const handlers = new Map<string, Function>();
	let aborts = 0;
	const ctx = { model: { provider: "local" }, abort() { aborts++; } };
	registerSingleAgentBudget({ on: (name: string, fn: Function) => handlers.set(name, fn) } as any);
	handlers.get("message_end")!({ message: { role: "toolResult", usage: { input: 999 } } }, ctx);
	assert.equal(aborts, 0);
	handlers.get("message_end")!({ message: { role: "assistant", usage: { input: 4, output: 2, cacheRead: 3, cacheWrite: 1 } } }, ctx);
	assert.equal(aborts, 1);
	assert.equal(handlers.get("tool_call")!({ toolName: "read" }).terminate, true);
	handlers.get("before_provider_request")!({}, ctx);
	assert.equal(aborts, 2);
});

test("local and cloud cached tokens share organization totals but only cloud consumes cloud cap", (t) => {
	t.mock.method(console, "error", () => {});
	const budget = registerOrganizationBudget({ on() {} } as any, "fixture", "", { PI_AGENT_MAX_CLOUD_TOKENS: "5", PI_AGENT_MAX_TOKENS: "100" });
	const ctx = { abort() {} } as any;
	budget.account({ input: 20, output: 2 }, "local", ctx);
	assert.equal(budget.signal.aborted, false);
	budget.account({ input: 1, cacheRead: 3 }, "deepseek", ctx);
	assert.equal(budget.signal.aborted, false);
	budget.account({ output: 1 }, undefined, ctx);
	assert.equal(budget.signal.aborted, true);
	assert.equal(budget.snapshot().tokens, 27);
	assert.equal(budget.snapshot().cloudTokens, 5);
	assert.match(budget.snapshot().stopReason!, /cloud token/);
});
