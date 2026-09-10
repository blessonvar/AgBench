import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { registerCloudLocal, CLOUD_TOOLS } from "../../../../../agents/cl/controller.ts";
import { STAGE_REPORT_TYPE } from "../../../../../agents/cl/contract.ts";

const assignment = { goal: "Implement the conversion", input_refs: [{ node: "workspace", path: "/app/input.txt" }], instructions: "Reuse existing files", output_contract: "Write /app/result.txt and check it" };
const report = { status: "completed", summary: "Stage completed", artifacts: [{ node: "workspace", path: "/app/result.txt" }], evidence: [], unresolved: [] };
const reportEvent = (value = report) => ({ type: "tool_execution_end", toolName: "report_stage", isError: false,
    result: { details: { type: STAGE_REPORT_TYPE, schema_version: 1, report: value } } });

function fixture(t: any, run = async (request: any) => {
    request.onEvent(reportEvent()); return { text: "ignored assistant prose", failed: false };
}, env = {}) {
    const directory = mkdtempSync(join(tmpdir(), "agbench-cl-controller-"));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const config = join(directory, "nodes.json");
    writeFileSync(config, JSON.stringify({ schema_version: 2, tools: ["read"],
        gateway: { transport: "unix", socket: "/unused/gateway.sock", token: "unused" },
        nodes: [{ id: "workspace", description: "Test environment" }] }));
    const hooks = new Map<string, Function[]>();
    let tool: any;
    let active: string[] = [];
    let aborts = 0;
    let closes = 0;
    const ctx = { cwd: "/fixture", model: { provider: "deepseek" }, abort() { aborts++; } };
    registerCloudLocal({
        on(name: string, handler: Function) { hooks.set(name, [...(hooks.get(name) ?? []), handler]); },
        registerTool(value: any) { tool = value; }, setActiveTools(names: string[]) { active = names; },
    } as any, { run, async close() { closes++; } }, "parent prompt", { AGBENCH_MCP_NODES_FILE: config, ...env });
    let sequence = 0;
    return { tool, ctx, get active() { return active; }, get aborts() { return aborts; }, get closes() { return closes; },
        hook(name: string, event = {}) { return hooks.get(name)?.map(fn => fn(event, ctx)); },
        guard(name: string) { return hooks.get("tool_call")!.at(-1)!({ toolName: name }, ctx); },
        call(params: any = assignment, signal?: AbortSignal) { return tool.execute(`call-${++sequence}`, params, signal, undefined, ctx); },
    };
}

test("Cloud inspects files with four read-only tools and delegates execution", async t => {
    const f = fixture(t); f.hook("session_start");
    assert.deepEqual(f.active, [...CLOUD_TOOLS]);
    assert.equal(f.tool.name, "execute_local");
    assert.equal(f.tool.executionMode, "sequential");
    for (const name of CLOUD_TOOLS) assert.equal(f.guard(name), undefined);
    for (const name of ["bash", "write", "edit", "subagent", "report_stage", "unexpected"]) assert.equal(f.guard(name).block, true);
    const result = await f.call();
    assert.equal(result.isError, false);
    assert.deepEqual(JSON.parse(result.content[0].text), { stage_id: "stage-1", ...report });
});

test("stages are sequential, reuse one executor, and pass only the new assignment", async t => {
    let release!: () => void;
    const pending = new Promise<void>(resolve => { release = resolve; });
    const requests: any[] = [];
    const f = fixture(t, async request => {
        requests.push(request); if (requests.length === 1) await pending;
        request.onEvent(reportEvent()); return { text: "", failed: false };
    });
    const first = f.call();
    assert.equal((await f.call()).isError, true);
    assert.equal(f.guard("read").block, true);
    release(); assert.equal((await first).isError, false);
    assert.equal((await f.call({ ...assignment, instructions: "Fix only newly discovered issues" })).isError, false);
    assert.equal(requests.length, 2); assert.equal(f.closes, 0);
    assert.equal(requests[1].role, "executor"); assert.equal(requests[1].toolAccess, "workload");
    assert.deepEqual(JSON.parse(requests[1].task), { stage_id: "stage-2", ...assignment, instructions: "Fix only newly discovered issues" });
    assert.equal(f.guard("read"), undefined);
    await Promise.all(f.hook("agent_settled")!); assert.equal(f.closes, 1);
});

test("invalid assignments and pre-admission cancellation do not run or consume a stage", async t => {
    const f = fixture(t);
    const abort = new AbortController(); abort.abort();
    for (const invalid of [{ ...assignment, input_refs: [{ node: "other", path: "/app/a" }] },
        { ...assignment, input_refs: [{ node: "workspace", path: "relative" }] }, { ...assignment, tasks: [] }]) {
        const result = await f.call(invalid); assert.equal(result.isError, true); assert.equal(result.details.organization.stages, 0);
    }
    assert.equal((await f.call(assignment, abort.signal)).details.organization.stages, 0);
    assert.equal((await f.call()).details.organization.stages, 1);
});

test("only a validated report_stage event completes the protocol", async t => {
    for (const mode of ["missing", "bad", "duplicate", "failure"]) {
        const f = fixture(t, async request => {
            if (mode === "bad") request.onEvent(reportEvent({ ...report, summary: "" }));
            if (["duplicate", "failure"].includes(mode)) request.onEvent(reportEvent());
            if (mode === "duplicate") request.onEvent(reportEvent());
            return { text: JSON.stringify(report), failed: mode === "failure" };
        });
        assert.equal((await f.call()).isError, true, mode);
    }
    for (const status of ["blocked", "needs_decision"]) {
        const f = fixture(t, async request => { request.onEvent(reportEvent({ ...report, status, unresolved: ["More information is needed"] })); return { text: "", failed: false }; });
        const result = await f.call(); assert.equal(result.isError, false); assert.equal(JSON.parse(result.content[0].text).status, status);
    }
});

test("parent and every local stage account usage once without default cumulative token caps", async t => {
    const f = fixture(t, async request => {
        request.onUsage({ input: 300000, output: 100, cacheRead: 400, cacheWrite: 50 }, "local");
        request.onEvent(reportEvent()); return { text: "", failed: false };
    });
    f.hook("message_end", { message: { role: "assistant", provider: "deepseek", usage: { input: 9, output: 1 } } });
    const result = await f.call(); assert.equal(result.isError, false);
    assert.equal(result.details.organization.localTokens, 300550);
    assert.equal(result.details.organization.cloudTokens, 10);
    assert.equal(result.details.organization.maxTokens, null);
    assert.equal(result.details.organization.maxCloudTokens, null);
    assert.equal(f.aborts, 0);
});

test("one deadline cancels the active stage and settled cleans up the local process", async t => {
    t.mock.method(console, "error", () => {}); t.mock.timers.enable({ apis: ["setTimeout"] });
    const f = fixture(t, async request => {
        await new Promise<void>(resolve => request.signal.addEventListener("abort", () => resolve(), { once: true }));
        request.onEvent(reportEvent()); return { text: "", failed: false };
    }, { PI_AGENT_TIMEOUT_SECONDS: "1" });
    f.hook("before_agent_start", { systemPrompt: "base" });
    const result = f.call(); t.mock.timers.tick(1000);
    assert.equal((await result).isError, true); assert.equal(f.aborts, 1);
    assert.equal(f.guard("read").terminate, true);
    await Promise.all(f.hook("session_shutdown")!); assert.equal(f.closes, 1);
});

test("external cancellation reaches the active session and failed stages do not hide it", async t => {
    const abort = new AbortController();
    const f = fixture(t, async request => { abort.abort(); assert.equal(request.signal.aborted, true); request.onEvent(reportEvent()); return { text: "", failed: false }; });
    assert.equal((await f.call(assignment, abort.signal)).isError, true);
});
