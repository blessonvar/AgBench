import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setImmediate as tick } from "node:timers/promises";
import test from "node:test";
import { registerLocalCloud, LOCAL_TOOLS } from "../../../../../agents/lc/controller.ts";
import { HELP_REPORT_TYPE } from "../../../../../agents/lc/contract.ts";

const assignment = { reason: "difficult_problem", goal: "Fix the parser", input_refs: [{ node: "workspace", path: "/app/parser.py" }], observations: [], constraints: "Keep the public API", output_contract: "Return a candidate patch and checks" };
const report = { status: "proposal_ready", summary: "Inspect the quoted field boundary", artifacts: [], evidence: [], next_actions: ["Run the public parser checks"], unresolved: [] };
const reportEvent = (value = report) => ({ type: "tool_execution_end", toolName: "submit_help", isError: false, result: { details: { type: HELP_REPORT_TYPE, schema_version: 1, report: value } } });
const followUp = (result: any, observation = "The quoted field now passes") => ({ ...assignment, follow_up: {
    issue_id: result.details.issue_id, previous_consultation: result.details.consultation_id,
    actions_taken: ["Apply the candidate patch and run public checks"], new_evidence: [observation],
} });

function fixture(t: any, run = async (request: any, _session: number) => {
    request.onEvent(reportEvent()); return { text: "ignored prose", failed: false };
}, env = {}) {
    const directory = mkdtempSync(join(tmpdir(), "agbench-lc-controller-"));
    const config = join(directory, "nodes.json");
    writeFileSync(config, JSON.stringify({ schema_version: 2, tools: ["read", "publish_help_artifacts"],
        gateway: { transport: "unix", socket: "/unused/gateway.sock", token: "unused" }, nodes: [{ id: "workspace", description: "Task node" }] }));
    const hooks = new Map<string, Function[]>();
    let tool: any, active: string[] = [], created = 0, aborts = 0;
    const closed: number[] = [];
    const requests: any[] = [];
    const ctx = { cwd: "/fixture", model: { provider: "local" }, abort() { aborts++; } };
    const pi: any = {
        on(name: string, fn: Function) { hooks.set(name, [...(hooks.get(name) ?? []), fn]); },
        registerTool(value: any) { tool = value; },
        getAllTools: () => [...LOCAL_TOOLS, "publish_help_artifacts", "submit_help", "unexpected"].map(name => ({ name })),
        setActiveTools(names: string[]) { active = names; },
    };
    registerLocalCloud(pi, () => {
        const id = ++created;
        return { async run(request: any) { requests.push({ session: id, ...request }); return run(request, id); }, async close() { closed.push(id); } };
    }, "Local fixture", { AGBENCH_MCP_NODES_FILE: config, ...env });
    const emit = async (name: string, event: any = {}) => { for (const fn of hooks.get(name) ?? []) await fn(event, ctx); };
    t.after(async () => { await emit("session_shutdown"); rmSync(directory, { recursive: true, force: true }); });
    let sequence = 0;
    return { emit, tool, requests, closed, ctx, get created() { return created; }, get aborts() { return aborts; }, get active() { return active; },
        guard(name: string) { return hooks.get("tool_call")!.at(-1)!({ toolName: name }, ctx); },
        call(params: any = assignment, signal?: AbortSignal) { return tool.execute(`local-${++sequence}`, params, signal, undefined, ctx); },
    };
}

test("zero help creates no Cloud session and Local exposes only execution tools and consult_cloud", async t => {
    const f = fixture(t); await f.emit("session_start");
    assert.deepEqual(f.active, [...LOCAL_TOOLS]);
    assert.equal(f.created, 0); assert.equal(f.tool.executionMode, "sequential");
    for (const name of LOCAL_TOOLS) assert.equal(f.guard(name), undefined);
    for (const name of ["publish_help_artifacts", "submit_help", "execute_local", "unexpected"]) assert.equal(f.guard(name).block, true);
    await f.emit("agent_settled"); assert.deepEqual(f.closed, []);
    assert.equal((await f.call()).isError, true);
});

test("consultations have no count cap; same-issue follow-ups reuse context and new issues replace it", async t => {
    const f = fixture(t);
    let result = await f.call(); assert.equal(result.isError, false);
    assert.deepEqual(JSON.parse(result.content[0].text), { issue_id: "issue-1", consultation_id: "consultation-1", ...report });
    for (let i = 0; i < 5; i++) { result = await f.call(followUp(result, `Public check result ${i}`)); assert.equal(result.isError, false, result.content[0].text); }
    assert.equal(f.created, 1); assert.deepEqual(f.closed, []);
    assert.equal(result.details.organization.consultations, 6);
    assert.equal(Object.hasOwn(result.details.organization, "maxConsultations"), false);
    const next = await f.call({ ...assignment, goal: "Solve another independent issue" });
    assert.equal(next.isError, false); assert.equal(f.created, 2); assert.deepEqual(f.closed, [1]);
    assert.equal(next.details.issue_id, "issue-2");
    assert.equal((await f.call(followUp(result, "Late evidence for old issue"))).isError, true);
    assert.ok(f.requests.every(request => request.role === "specialist" && request.toolAccess === "workload"));
    assert.equal(JSON.parse(f.requests[1].task).follow_up.previous_consultation, "consultation-1");
    assert.equal(JSON.parse(f.requests[6].task).follow_up, undefined);
    await f.emit("agent_settled"); await f.emit("session_shutdown"); assert.deepEqual(f.closed, [1, 2]);
});

test("follow-ups require current IDs and fresh evidence before session admission", async t => {
    const f = fixture(t);
    const first = await f.call({ ...assignment, observations: ["exit 1"] });
    for (const request of [followUp(first, " exit 1 "),
        { ...followUp(first), follow_up: { ...followUp(first).follow_up, previous_consultation: "unknown" } },
        { ...followUp(first), follow_up: { ...followUp(first).follow_up, new_evidence: [] } }]) {
        assert.equal((await f.call(request)).isError, true);
    }
    assert.equal(f.requests.length, 1);
    const second = await f.call(followUp(first, "exit 2")); assert.equal(second.isError, false);
    assert.equal((await f.call(followUp(second, "exit 1"))).isError, true);
});

test("invalid requests and canceled admission do not start a Cloud session", async t => {
    const f = fixture(t);
    for (const request of [{ ...assignment, input_refs: [{ node: "other", path: "/app/a" }] }, { ...assignment, goal: " " },
        { ...assignment, input_refs: [{ node: "workspace", path: "/tests/answer" }] }, { ...assignment, tasks: [] }]) {
        assert.equal((await f.call(request)).isError, true);
    }
    assert.equal((await f.call(assignment, AbortSignal.abort())).isError, true);
    assert.equal(f.created, 0);
});

test("Local waits for one Cloud consultation and rejects entire mixed consultation batches", async t => {
    let release!: () => void;
    const pending = new Promise<void>(resolve => { release = resolve; });
    const f = fixture(t, async request => { await pending; request.onEvent(reportEvent()); return { failed: false, text: "" }; });
    const first = f.call();
    assert.equal((await f.call()).isError, true); assert.equal(f.guard("bash").block, true);
    release(); assert.equal((await first).isError, false); assert.equal(f.guard("bash"), undefined);
    await f.emit("message_end", { message: { role: "assistant", usage: {}, content: [{ type: "toolCall", name: "write" }, { type: "toolCall", name: "consult_cloud" }] } });
    assert.equal(f.guard("write").block, true); assert.equal(f.guard("consult_cloud").block, true);
    assert.equal((await f.call()).isError, true); assert.equal(f.requests.length, 1);
    await f.emit("message_end", { message: { role: "assistant", usage: {}, content: [{ type: "toolCall", name: "consult_cloud" }] } });
    assert.equal((await f.call()).isError, false);
});

test("only valid submit_help completes a consultation; failed sessions close and require explicit new issues", async t => {
    for (const mode of ["missing", "bad", "duplicate", "failure", "throw"]) {
        const f = fixture(t, async request => {
            if (mode === "bad") request.onEvent(reportEvent({ ...report, summary: "" }));
            if (["duplicate", "failure"].includes(mode)) request.onEvent(reportEvent());
            if (mode === "duplicate") request.onEvent(reportEvent());
            if (mode === "throw") throw new Error("Provider connection failed");
            return { text: JSON.stringify(report), failed: mode === "failure" };
        });
        const first = await f.call(); assert.equal(first.isError, true, mode); assert.deepEqual(f.closed, [1]);
        assert.equal((await f.call(followUp(first))).isError, true); assert.equal(f.created, 1);
        await f.call(); assert.equal(f.created, 2);
    }
    for (const status of ["needs_evidence", "blocked"]) {
        const f = fixture(t, async request => { request.onEvent(reportEvent({ ...report, status })); return { text: "", failed: false }; });
        const result = await f.call(); assert.equal(result.isError, false); assert.equal(result.details.report.status, status);
    }
});

test("parent and all Cloud calls account usage without default cumulative token limits", async t => {
    const f = fixture(t, async request => {
        request.onUsage({ input: 300000, output: 100, cacheRead: 400, cacheWrite: 50 }, "deepseek");
        request.onEvent(reportEvent()); return { text: "", failed: false };
    });
    await f.emit("message_end", { message: { role: "assistant", content: [], provider: "local", usage: { input: 9, output: 1 } } });
    const first = await f.call(), result = await f.call(followUp(first));
    assert.equal(result.isError, false); assert.equal(result.details.organization.localTokens, 10);
    assert.equal(result.details.organization.cloudTokens, 601100);
    assert.equal(result.details.organization.maxTokens, null); assert.equal(result.details.organization.maxCloudTokens, null);
    assert.equal(f.aborts, 0); assert.ok(result.details.duration_ms >= 0);
});

test("one shared deadline cancels the active Cloud session without granting a new consultation budget", async t => {
    t.mock.method(console, "error", () => {}); t.mock.timers.enable({ apis: ["setTimeout"] });
    const f = fixture(t, async request => {
        await new Promise<void>(resolve => request.signal.addEventListener("abort", () => resolve(), { once: true }));
        request.onEvent(reportEvent()); return { text: "", failed: false };
    }, { PI_AGENT_TIMEOUT_SECONDS: "1" });
    await f.emit("before_agent_start", { systemPrompt: "base" });
    const pending = f.call(); await tick(); t.mock.timers.tick(1000);
    assert.equal((await pending).isError, true); assert.equal(f.aborts, 1); assert.deepEqual(f.closed, [1]);
    assert.equal((await f.call()).isError, true); assert.equal(f.created, 1); assert.equal(f.guard("read").terminate, true);
});

test("external cancellation reaches the child and closes it before returning the error", async t => {
    const abort = new AbortController();
    const f = fixture(t, async request => { abort.abort(); assert.equal(request.signal.aborted, true); request.onEvent(reportEvent()); return { text: "", failed: false }; });
    assert.equal((await f.call(assignment, abort.signal)).isError, true); assert.deepEqual(f.closed, [1]);
});
