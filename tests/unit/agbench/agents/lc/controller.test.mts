import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setImmediate as tick } from "node:timers/promises";
import test from "node:test";
import { registerLocalCloud, LOCAL_TOOLS } from "../../../../../agents/lc/controller.ts";
import { HELP_REPORT_TYPE } from "../../../../../agents/lc/contract.ts";

const assignment = { question: "How should I fix the parser?", context: "Keep the public API; provide a candidate patch and checks.", input_refs: [{ node: "workspace", path: "/app/parser.py" }] };
const report = { status: "proposal_ready", summary: "Inspect the quoted field boundary", artifacts: [], evidence: [], next_actions: ["Run the public parser checks"], unresolved: [] };
const reportEvent = (value = report) => ({ type: "tool_execution_end", toolName: "submit_help", isError: false, result: { details: { type: HELP_REPORT_TYPE, schema_version: 1, report: value } } });
const followUp = (result: any, question = "Why does that change handle quoted fields?") => ({ question, follow_up: {
    issue_id: result.details.issue_id, previous_consultation: result.details.consultation_id,
} });

function fixture(t: any, run = async (request: any, _session: number) => {
    request.onEvent(reportEvent()); return { text: "ignored prose", failed: false };
}, env = {}, executeCheck = async (params: any, _signal?: AbortSignal) => ({ status: "passed", node: params.node, command: params.command, output: "Check passed" })) {
    const directory = mkdtempSync(join(tmpdir(), "agbench-lc-controller-"));
    const config = join(directory, "nodes.json");
    writeFileSync(config, JSON.stringify({ schema_version: 2, tools: ["read", "publish_help_artifacts"],
        gateway: { transport: "unix", socket: "/unused/gateway.sock", token: "unused" }, nodes: [{ id: "workspace", description: "Task node" }] }));
    const hooks = new Map<string, Function[]>();
    const tools = new Map<string, any>();
    const messages: any[] = [];
    let active: string[] = [], created = 0, aborts = 0;
    const closed: number[] = [];
    const requests: any[] = [];
    const ctx = { cwd: "/fixture", model: { provider: "local", id: "local-fixture", maxTokens: 8192 }, abort() { aborts++; } };
    const pi: any = {
        on(name: string, fn: Function) { hooks.set(name, [...(hooks.get(name) ?? []), fn]); },
        registerTool(value: any) { tools.set(value.name, value); },
        sendMessage(message: any, options: any) { messages.push({ message, options }); },
        getAllTools: () => [...LOCAL_TOOLS, "continue_local", "publish_help_artifacts", "submit_help", "unexpected"].map(name => ({ name })),
        setActiveTools(names: string[]) { active = names; },
    };
    registerLocalCloud(pi, () => {
        const id = ++created;
        return { async run(request: any) { requests.push({ session: id, ...request }); return run(request, id); }, async close() { closed.push(id); } };
    }, "Local fixture", { AGBENCH_MCP_NODES_FILE: config, ...env }, executeCheck as any);
    const emit = async (name: string, event: any = {}) => {
        for (const fn of hooks.get(name) ?? []) {
            const result = await fn(event, ctx);
            if (name === "message_end" && result?.message && result.message !== event.message) {
                for (const key of Object.keys(event.message)) delete event.message[key];
                Object.assign(event.message, result.message);
            }
        }
    };
    t.after(async () => { await emit("session_shutdown"); rmSync(directory, { recursive: true, force: true }); });
    let sequence = 0;
    const tool = tools.get("consult_cloud");
    return { emit, tool, tools, messages, requests, closed, ctx, get created() { return created; }, get aborts() { return aborts; }, get active() { return active; },
        guard(name: string) { return hooks.get("tool_call")!.at(-1)!({ toolName: name, toolCallId: name, input: {} }, ctx); },
        runCheck(params: any, signal?: AbortSignal) { return tools.get("run_check").execute(`run-${++sequence}`, params, signal, undefined, ctx); },
        check(params: any, signal?: AbortSignal) { return tools.get("report_check").execute(`check-${++sequence}`, params, signal, undefined, ctx); },
        call(params: any = assignment, signal?: AbortSignal) { return tool.execute(`local-${++sequence}`, params, signal, undefined, ctx); },
    };
}

test("Local starts with task and check tools and finishes independently without Cloud", async t => {
    const f = fixture(t); await f.emit("session_start");
    assert.deepEqual(f.active, [...LOCAL_TOOLS]);
    assert.deepEqual(new Set(LOCAL_TOOLS), new Set(["read", "bash", "edit", "write", "ls", "find", "grep", "consult_cloud", "run_check", "report_check"]));
    assert.equal(f.created, 0); assert.equal(f.tool.executionMode, "sequential");
    assert.equal(f.tools.has("continue_local"), false);
    for (const name of LOCAL_TOOLS) assert.equal(f.guard(name), undefined);
    for (const name of ["continue_local", "publish_help_artifacts", "submit_help", "execute_local", "unexpected"]) assert.equal(f.guard(name).block, true);
    await f.emit("turn_end", { message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text: "Done" }] }, toolResults: [] });
    assert.equal(f.messages.length, 0); assert.equal(f.created, 0);
    await f.emit("agent_settled"); assert.deepEqual(f.closed, []);
    assert.equal((await f.call()).isError, true);
});

test("manual consultation remains optional and records the current review policy", async t => {
    const f = fixture(t); await f.emit("session_start");
    assert.equal((await f.call({ question: "" })).isError, true);
    assert.deepEqual(f.active, [...LOCAL_TOOLS]); assert.equal(f.created, 0);
    const result = await f.call(); assert.equal(result.isError, false);
    assert.equal(f.created, 1); assert.deepEqual(f.active, [...LOCAL_TOOLS]);
    assert.equal(result.details.organization.consultationPolicy, "review-v7");
});

const thinkingLength = { role: "assistant", provider: "local", stopReason: "length", content: [{ type: "thinking", thinking: "UNFINISHED_REASONING_SENTINEL" }], usage: { input: 10, output: 8192 } };

for (const content of [thinkingLength.content, [{ type: "text", text: "PARTIAL_ANSWER_SENTINEL" }], [],
    [{ type: "thinking", thinking: "MIXED_THINKING_SENTINEL" }, { type: "text", text: "MIXED_TEXT_SENTINEL" }]]) {
    test(`every output-limit content shape invokes Cloud before Local resumes: ${content.map(block => block.type).join("+") || "empty"}`, async t => {
        const f = fixture(t, async request => {
            request.onUsage({ input: 12, output: 4, cacheRead: 2 }, "deepseek");
            request.onEvent(reportEvent()); return { text: "", failed: false };
        });
        await f.emit("session_start");
        const message = { ...thinkingLength, content };
        await f.emit("message_end", { message });
        await f.emit("turn_end", { message, toolResults: [] });
        await tick();
        assert.equal(f.created, 1); assert.equal(f.requests.length, 1);
        const request = f.requests[0];
        assert.equal(request.metadata.phase, "review");
        assert.equal(request.metadata.trigger, "output_limit");
        assert.equal(request.metadata.consultation_policy, "review-v7");
        assert.ok(request.metadata.review_id);
        for (const block of content) assert.ok(request.task.includes("thinking" in block ? block.thinking : block.text));
        assert.equal(f.messages.length, 0, "Do not bypass Pi's post-agent compaction boundary");
        await f.emit("agent_end", { messages: [message] });
        assert.equal(f.messages.length, 1);
        await f.emit("agent_end", { messages: [message] });
        assert.equal(f.messages.length, 1);
        const review = f.messages[0].message;
        await f.emit("message_end", { message: Object.assign(review, { role: "custom" }) });
        assert.equal(review.customType, "agbench.lc.review");
        assert.equal(review.details.reason, "output_limit");
        assert.equal(review.details.review_id, request.metadata.review_id);
        assert.equal(review.details.result.isError, false);
        assert.equal(review.details.result.details.organization.localTokens, 8202);
        assert.equal(review.details.result.details.organization.cloudTokens, 18);
        assert.deepEqual(f.messages[0].options, { deliverAs: "steer" });
        assert.deepEqual(f.active, [...LOCAL_TOOLS]);
        assert.equal(f.guard("write"), undefined);
        await f.emit("session_shutdown"); assert.deepEqual(f.closed, [1]);
    });
}

test("truncated tool calls retain original evidence and release review only at the agent boundary", async t => {
    const records: any[] = [];
    t.mock.method(console, "error", (line: string) => { records.push(JSON.parse(line)); });
    const f = fixture(t); await f.emit("session_start");
    const message = { ...thinkingLength, content: [{ type: "toolCall", id: "partial", name: "bash", arguments: { command: "INCOMPLETE_COMMAND_SENTINEL" } }] };
    await f.emit("message_end", { message });
    assert.ok(message.content.every((block: any) => block.type !== "toolCall"));
    assert.equal(message.stopReason, "length"); assert.equal(message.usage.output, 8192);
    const audit = records.find(record => record.type === "agbench.lc.truncated_response");
    assert.equal(audit.event, "tool_calls_discarded");
    assert.equal(audit.assistant.stopReason, "length");
    assert.equal(audit.assistant.usage.output, 8192);
    assert.deepEqual(audit.tool_calls, [{ index: 0, content: { type: "toolCall", id: "partial", name: "bash", arguments: { command: "INCOMPLETE_COMMAND_SENTINEL" } } }]);
    await f.emit("turn_end", { message, toolResults: [] });
    assert.equal(f.created, 1);
    assert.match(f.requests[0].task, /INCOMPLETE_COMMAND_SENTINEL/);
    assert.equal(f.messages.length, 0);
    await f.emit("agent_end", { messages: [message] });
    assert.deepEqual(f.messages[0].options, { deliverAs: "steer" });
    assert.equal(f.guard("bash"), undefined);
});

test("shutdown between review and the agent boundary cannot enqueue a continuation", async t => {
    const f = fixture(t);
    await f.emit("turn_end", { message: thinkingLength, toolResults: [] });
    assert.equal(f.requests.length, 1); assert.equal(f.messages.length, 0);
    await f.emit("session_shutdown");
    await f.emit("agent_end", { messages: [thinkingLength] });
    assert.equal(f.messages.length, 0); assert.deepEqual(f.closed, [1]);
});

test("context-clamped length waits for successful native compaction before releasing review", async t => {
    const f = fixture(t);
    const message = { ...thinkingLength, model: "local-fixture", usage: { input: 8190, output: 1 } };
    await f.emit("turn_end", { message, toolResults: [] });
    await f.emit("agent_end", { messages: [message] });
    assert.equal(f.created, 1); assert.equal(f.messages.length, 0);
    await f.emit("session_compact", { reason: "overflow", willRetry: true });
    assert.equal(f.messages.length, 1);
    assert.deepEqual(f.messages[0].options, { deliverAs: "steer" });
    await f.emit("session_compact", { reason: "overflow", willRetry: true });
    assert.equal(f.messages.length, 1);
});

test("a context-clamped recovery that settles without compaction never releases queued review", async t => {
    const f = fixture(t);
    const message = { ...thinkingLength, model: "local-fixture", usage: { input: 8190, output: 1 } };
    await f.emit("turn_end", { message, toolResults: [] });
    await f.emit("agent_end", { messages: [message] });
    await f.emit("agent_settled");
    assert.equal(f.messages.length, 0); assert.deepEqual(f.closed, [1]);
    await f.emit("session_compact", { reason: "overflow", willRetry: true });
    assert.equal(f.messages.length, 0); assert.equal(f.created, 1);
});

test("normal final answers and terminal provider failures do not request review", async t => {
    const f = fixture(t); await f.emit("session_start");
    for (const stopReason of ["stop", "error", "aborted"]) {
        await f.emit("turn_end", { message: { ...thinkingLength, stopReason }, toolResults: [] });
    }
    assert.equal(f.messages.length, 0); assert.equal(f.created, 0);
    await f.emit("session_shutdown"); await f.emit("turn_end", { message: thinkingLength, toolResults: [] });
    assert.equal(f.messages.length, 0);
});

test("automatic review retains the original deadline and closes on expiry", async t => {
    t.mock.method(console, "error", () => {}); t.mock.timers.enable({ apis: ["setTimeout"] });
    const f = fixture(t, async request => {
        await new Promise<void>(resolve => request.signal.addEventListener("abort", () => resolve(), { once: true }));
        return { text: "Canceled review", failed: true };
    }, { PI_AGENT_TIMEOUT_SECONDS: "1" });
    await f.emit("before_agent_start", { systemPrompt: "base" });
    t.mock.timers.tick(900);
    const pending = f.emit("turn_end", { message: thinkingLength, toolResults: [] });
    await tick(); assert.equal(f.requests.length, 1); assert.equal(f.requests[0].signal.aborted, false);
    t.mock.timers.tick(100); await pending; await tick();
    assert.equal(f.requests[0].signal.aborted, true); assert.ok(f.aborts >= 1); assert.deepEqual(f.closed, [1]);
    assert.equal(f.guard("write").terminate, true);
    await f.emit("turn_end", { message: thinkingLength, toolResults: [] });
    assert.equal(f.created, 1); assert.equal((await f.call()).isError, true);
});

test("passed checks stay local while failed semantic checks send the latest observed evidence to Cloud", async t => {
    const f = fixture(t); await f.emit("session_start");
    assert.equal(f.tools.get("report_check").executionMode, "sequential");
    assert.equal(f.tools.get("run_check").executionMode, "sequential");
    const passed = await f.check({ status: "passed", summary: "The output satisfies the shape check" });
    assert.equal(passed.isError, false); assert.equal(passed.details.check.status, "passed");
    assert.equal(f.created, 0);
    await f.emit("tool_result", { toolName: "bash", toolCallId: "observed-check", input: { command: "python check_shape.py" },
        content: [{ type: "text", text: "ACTUAL_OBSERVATION_SENTINEL: semantic mismatch" }], details: { node: "workspace" }, isError: false });
    const failed = await f.check({ status: "failed", summary: "The successful command revealed a semantic mismatch", input_refs: [{ node: "workspace", path: "/app/output.json" }] });
    assert.equal(failed.details.check.status, "failed");
    assert.equal(f.created, 1); assert.equal(f.requests[0].metadata.trigger, "check_failed");
    assert.match(f.requests[0].task, /ACTUAL_OBSERVATION_SENTINEL/);
    assert.match(f.requests[0].task, /semantic mismatch/);
    assert.match(f.requests[0].task, /\/app\/output.json/);
    assert.match(JSON.stringify(failed), /Inspect the quoted field boundary/);
    assert.equal(f.guard("write").block, true);
    await f.emit("turn_end", { message: { ...thinkingLength, stopReason: "toolUse", content: [] }, toolResults: [] });
    assert.equal(f.guard("write"), undefined);
});

test("execution-time checks preserve stdout and request review only for a failed process", async t => {
    const calls: any[] = [];
    const f = fixture(t, undefined, {}, async (params: any, signal?: AbortSignal) => {
        calls.push({ params, signal });
        const failed = params.command === "python failing_check.py";
        return { status: failed ? "failed" : "passed", node: params.node, command: params.command,
            output: failed ? "ACTUAL_FAILED_CHECK_STDOUT: expected 2, received 3" : "All checks passed" };
    });
    const first = await f.runCheck({ node: "workspace", command: "python passing_check.py" });
    assert.equal(first.isError, false); assert.equal(first.details.check.status, "passed"); assert.equal(f.created, 0);
    const second = await f.runCheck({ node: "workspace", command: "python failing_check.py" });
    assert.equal(second.details.check.status, "failed");
    assert.equal(second.details.review.isError, false);
    assert.equal(f.requests.length, 1); assert.equal(f.requests[0].metadata.trigger, "check_failed");
    assert.match(f.requests[0].task, /ACTUAL_FAILED_CHECK_STDOUT/);
    assert.match(JSON.stringify(second), /ACTUAL_FAILED_CHECK_STDOUT/);
    assert.deepEqual(calls.map(call => call.params.command), ["python passing_check.py", "python failing_check.py"]);
    assert.equal(calls.every(call => call.signal instanceof AbortSignal), true);
});

test("external cancellation reaches an active failed-check review and terminates Local", async t => {
    const abort = new AbortController();
    const f = fixture(t, async request => {
        abort.abort(); assert.equal(request.signal.aborted, true);
        return { text: "Canceled check review", failed: true };
    });
    const result = await f.check({ status: "failed", summary: "The result violates the expected invariant" }, abort.signal);
    assert.equal(result.isError, true); assert.deepEqual(f.closed, [1]);
    assert.equal(f.guard("write").terminate, true);
});

test("invalid or canceled check reports cannot create fabricated failures or launch Cloud", async t => {
    const f = fixture(t);
    for (const value of [{}, { status: "failed", summary: " " }, { status: "unknown", summary: "Observed result" },
        { status: "failed", summary: "Observed result", input_refs: [{ node: "workspace", path: "/tests/private" }] }]) {
        await assert.rejects(f.check(value));
    }
    assert.equal((await f.check({ status: "failed", summary: "Observed failure" }, AbortSignal.abort())).isError, true);
    assert.equal(f.created, 0);
});

for (const mode of ["missing", "bad", "failure", "throw"]) {
    test(`mandatory review ${mode} terminates Local explicitly and never silently retries`, async t => {
        const records: any[] = [];
        t.mock.method(console, "error", (line: string) => { records.push(JSON.parse(line)); });
        const f = fixture(t, async request => {
            if (mode === "bad") request.onEvent(reportEvent({ ...report, summary: "" }));
            if (mode === "throw") throw new Error("Review provider failed");
            return { text: "No valid review available", failed: mode === "failure" };
        });
        await f.emit("turn_end", { message: thinkingLength, toolResults: [] });
        await tick();
        assert.equal(f.created, 1); assert.deepEqual(f.closed, [1]); assert.ok(f.aborts >= 1);
        assert.equal(f.messages.length, 0);
        const record = records.find(record => record.type === "agbench.lc.review" && record.event === "finished");
        assert.equal(record.isError, true); assert.ok(record.error); assert.equal(record.reason, "output_limit");
        assert.equal(f.guard("write").terminate, true);
        await f.emit("turn_end", { message: thinkingLength, toolResults: [] });
        await tick();
        assert.equal(f.created, 1);
    });
}

test("shutdown cancels an active mandatory review and closes its session", async t => {
    const f = fixture(t, async request => {
        await new Promise<void>(resolve => request.signal.addEventListener("abort", () => resolve(), { once: true }));
        return { text: "Review canceled", failed: true };
    });
    const pending = f.emit("turn_end", { message: thinkingLength, toolResults: [] });
    await tick(); await f.emit("session_shutdown"); await pending;
    assert.equal(f.requests[0].signal.aborted, true); assert.deepEqual(f.closed, [1]);
    assert.equal(f.guard("read").terminate, true);
});

test("consultations have no count cap; all questions reuse the task conversation", async t => {
    const f = fixture(t);
    let result = await f.call(); assert.equal(result.isError, false);
    assert.deepEqual(JSON.parse(result.content[0].text), { issue_id: "issue-1", consultation_id: "consultation-1", ...report });
    for (let i = 0; i < 5; i++) { result = await f.call(followUp(result, `Can you clarify proposal detail ${i}?`)); assert.equal(result.isError, false, result.content[0].text); }
    assert.equal(f.created, 1); assert.deepEqual(f.closed, []);
    assert.equal(result.details.organization.consultations, 6);
    assert.equal(Object.hasOwn(result.details.organization, "maxConsultations"), false);
    const next = await f.call({ ...assignment, question: "How should I solve another independent issue?" });
    assert.equal(next.isError, false); assert.equal(f.created, 1); assert.deepEqual(f.closed, []);
    assert.equal(next.details.issue_id, "issue-1");
    assert.equal((await f.call(followUp(result, "Clarify the previous issue"))).isError, true);
    assert.ok(f.requests.every(request => request.role === "specialist" && request.toolAccess === "workload"));
    assert.equal(JSON.parse(f.requests[1].task).follow_up.previous_consultation, "consultation-1");
    assert.equal(JSON.parse(f.requests[6].task).follow_up, undefined);
    await f.emit("agent_settled"); await f.emit("session_shutdown"); assert.deepEqual(f.closed, [1]);
});

test("question-only help and pure clarification reuse Cloud context without fabricated progress", async t => {
    const f = fixture(t);
    const first = await f.call({ question: "Why does the parser reject quoted fields?" });
    assert.equal(first.isError, false);
    assert.deepEqual(JSON.parse(f.requests[0].task), {
        issue_id: "issue-1", consultation_id: "consultation-1",
        question: "Why does the parser reject quoted fields?", context: "", input_refs: [],
        task_instruction: "", observations: [], previous_consultation: null,
    });
    const second = await f.call(followUp(first));
    assert.equal(second.isError, false);
    const third = await f.call(followUp(second));
    assert.equal(third.isError, false);
    assert.equal(f.created, 1);
    assert.deepEqual(f.closed, []);
    assert.deepEqual(JSON.parse(f.requests[1].task), {
        issue_id: "issue-1", consultation_id: "consultation-2",
        question: "Why does that change handle quoted fields?", context: "", input_refs: [],
        observations: [], previous_consultation: "consultation-1",
        follow_up: { issue_id: "issue-1", previous_consultation: "consultation-1" },
    });
});

test("follow-ups reject stale or mismatched IDs before Cloud session admission", async t => {
    const f = fixture(t);
    const first = await f.call();
    const second = await f.call(followUp(first));
    assert.equal(second.isError, false);
    for (const request of [followUp(first),
        { ...followUp(second), follow_up: { ...followUp(second).follow_up, previous_consultation: "unknown" } },
        { ...followUp(second), follow_up: { ...followUp(second).follow_up, issue_id: "unknown" } }]) {
        assert.equal((await f.call(request)).isError, true);
    }
    assert.equal(f.requests.length, 2);
    assert.equal(f.created, 1);
    assert.equal((await f.call(followUp(second))).isError, false);
});

test("invalid requests and canceled admission do not start a Cloud session", async t => {
    const f = fixture(t);
    for (const request of [{ ...assignment, input_refs: [{ node: "other", path: "/app/a" }] }, { ...assignment, question: " " },
        { ...assignment, input_refs: [{ node: "workspace", path: "/tests/answer" }] }, { ...assignment, tasks: [] }]) {
        assert.equal((await f.call(request)).isError, true);
    }
    assert.equal((await f.call(assignment, AbortSignal.abort())).isError, true);
    assert.equal(f.created, 0);
});

test("Local waits for one Cloud consultation and accepts mixed batches outside an active consultation", async t => {
    let release!: () => void;
    const pending = new Promise<void>(resolve => { release = resolve; });
    const f = fixture(t, async request => { await pending; request.onEvent(reportEvent()); return { failed: false, text: "" }; });
    const first = f.call();
    assert.equal((await f.call()).isError, true); assert.equal(f.guard("bash").block, true);
    release(); assert.equal((await first).isError, false); assert.equal(f.guard("bash"), undefined);
    await f.emit("message_end", { message: { role: "assistant", usage: {}, content: [{ type: "toolCall", name: "write" }, { type: "toolCall", name: "consult_cloud" }] } });
    assert.equal(f.guard("write"), undefined); assert.equal(f.guard("consult_cloud"), undefined);
    assert.equal((await f.call()).isError, false); assert.equal(f.requests.length, 2);
    assert.equal(f.guard("write"), undefined);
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

const stopped = { role: "assistant", content: [{ type: "text", text: "Done" }], stopReason: "stop" };

for (const consulted of [false, true]) {
    test(`normal completion with Cloud participation ${consulted} adds no review and closes the session`, async t => {
        const f = fixture(t);
        if (consulted) await f.call();
        await f.emit("turn_end", { message: stopped }); await f.emit("agent_end");
        assert.equal(f.messages.length, 0);
        assert.equal(f.requests.length, consulted ? 1 : 0);
        assert.equal(f.tools.has("finish_task"), false);
        await f.emit("agent_settled");
        assert.deepEqual(f.closed, consulted ? [1] : []);
    });
}

test("native compaction starts while Cloud review is pending and delivery waits for both", async t => {
    let release!: () => void;
    const gate = new Promise<void>(resolve => { release = resolve; });
    const f = fixture(t, async request => { await gate; request.onEvent(reportEvent()); return { failed: false, text: "" }; });
    const message = { ...thinkingLength, model: "local-fixture", usage: { input: 8190, output: 1 } };
    await f.emit("turn_end", { message }); await f.emit("agent_end");
    assert.equal(f.created, 1); assert.equal(f.messages.length, 0);
    await f.emit("session_before_compact", { signal: new AbortController().signal });
    await f.emit("session_compact");
    assert.equal(f.messages.length, 1);
    let delivered = false;
    const messageEvent = { message: { ...f.messages[0].message, role: "custom" } };
    const pending = f.emit("message_end", messageEvent).then(() => { delivered = true; });
    await tick(); assert.equal(delivered, false);
    release(); await pending;
    assert.equal(delivered, true); assert.equal(messageEvent.message.customType, "agbench.lc.review");
    assert.equal(f.aborts, 0);
});
