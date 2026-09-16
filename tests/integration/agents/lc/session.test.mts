import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import test, { type TestContext } from "node:test";
import { registerLocalCloud, LOCAL_TOOLS } from "../../../../agents/lc/controller.ts";
import { createPersistentChild } from "../../../../runtime/pi/persistent-child.ts";

const root = fileURLToPath(new URL("../../../../", import.meta.url));
const tools = ["read", "bash", "edit", "write", "grep", "find", "ls"];
const tool = (name: string, args: unknown, id = name) => ({ type: "toolCall", id, name, arguments: args });
const step = (...content: unknown[]) => ({ content });
const report = (artifacts: unknown[] = []) => ({ status: "proposal_ready", summary: "Candidate ready for Local checks", artifacts, evidence: [], next_actions: ["Inspect and check the proposal"], unresolved: [] });


function fixture(t: TestContext, scriptsFor: (directory: string) => unknown[][], compactContext = false, failCompaction = false, overlap?: string) {
    const directory = mkdtempSync(join(tmpdir(), "agbench-lc-session-"));
    const trace = join(directory, "trace.jsonl");
    const config = join(directory, "mcp.json");
    const artifactRoot = join(directory, "artifacts");
    mkdirSync(artifactRoot);
    const workspaces = { task: join(directory, "task"), other: join(directory, "other") };
    for (const workspace of Object.values(workspaces)) mkdirSync(workspace);
    const scripts = scriptsFor(directory).map((content, index) => {
        const path = join(directory, `script-${index}.json`); writeFileSync(path, JSON.stringify(content)); return path;
    });
    writeFileSync(trace, "");
    writeFileSync(config, JSON.stringify({ schema_version: 2, tools: [...tools, "publish_help_artifacts"],
        gateway: { transport: "unix", socket: "/not-used/fixture.sock", token: "fixture" },
        nodes: Object.keys(workspaces).map(id => ({ id, description: `${id} fixture task node` })) }));
    const env: Record<string, string | undefined> = {
        PI_SUBAGENT_MODEL: "cloud/lc-scripted", PI_SUBAGENT_THINKING: "off", PI_OFFLINE: "1",
        PI_CODING_AGENT_DIR: join(directory, "pi-home"), AGBENCH_MCP_EXTENSION_FILE: undefined,
        AGBENCH_SUBAGENT_EVENT_FD: undefined, AGBENCH_MCP_NODES_FILE: config,
        AGBENCH_LC_TEST_SCRIPT: scripts[0], AGBENCH_LC_TEST_TRACE: trace,
        AGBENCH_LC_TEST_LOCAL_SCRIPT: join(directory, "local-script.json"),
        AGBENCH_LC_TEST_OVERLAP: overlap,
        AGBENCH_LC_TEST_WORKSPACES: JSON.stringify(workspaces), AGBENCH_LC_TEST_ARTIFACT_ROOT: artifactRoot,
    };
    if (compactContext) {
        mkdirSync(env.PI_CODING_AGENT_DIR!);
        writeFileSync(join(env.PI_CODING_AGENT_DIR!, "settings.json"), JSON.stringify({
            compaction: { enabled: true, reserveTokens: 2048, keepRecentTokens: 256 },
        }));
    }
    env.AGBENCH_LC_TEST_COMPACT_CONTEXT = compactContext ? "1" : undefined;
    env.AGBENCH_LC_TEST_COMPACTION_FAIL = failCompaction ? "1" : undefined;
    const previous = Object.fromEntries(Object.keys(env).map(key => [key, process.env[key]]));
    for (const [key, value] of Object.entries(env)) { if (value === undefined) delete process.env[key]; else process.env[key] = value; }
    let created = 0;
    const factory = () => {
        assert.ok(scripts[created], "Unexpected replacement Cloud session");
        process.env.AGBENCH_LC_TEST_SCRIPT = scripts[created++];
        return createPersistentChild({ policyId: "lc-integration", role: "specialist", systemPrompt: "Investigate the consultation, then hand off using submit_help.",
            extensions: [join(root, "tests/integration/agents/lc/fixtures/scripted.ts")], startupTimeoutMs: 15000, shutdownTimeoutMs: 500 });
    };
    const handlers = new Map<string, Function[]>();
    let consult: any;
    let active: string[] = [];
    const pi: any = {
        on(name: string, handler: Function) { handlers.set(name, [...(handlers.get(name) ?? []), handler]); },
        registerTool(value: any) { if (value.name === "consult_cloud") consult = value; },
        getAllTools() { return [...LOCAL_TOOLS, "publish_help_artifacts"].map(name => ({ name })); },
        setActiveTools(names: string[]) { active = names; },
    };
    registerLocalCloud(pi, factory, "Local fixture", { AGBENCH_MCP_NODES_FILE: config });
    const emit = async (name: string, event: unknown = {}) => { for (const handler of handlers.get(name) ?? []) await handler(event, { cwd: directory, abort() {} }); };
    t.after(async () => {
        await emit("session_shutdown");
        for (const [key, value] of Object.entries(previous)) { if (value === undefined) delete process.env[key]; else process.env[key] = value; }
        rmSync(directory, { recursive: true, force: true });
    });
    let sequence = 0;
    return {
        directory, artifactRoot, emit, get active() { return active; }, get created() { return created; },
        trace: () => readFileSync(trace, "utf8").split("\n").filter(Boolean).map(line => JSON.parse(line)),
        call: (question: string, extra: object = {}, signal?: AbortSignal) => consult.execute(`local-${++sequence}`,
            { question, ...extra }, signal, undefined, { cwd: directory, abort() {} }),
    };
}

async function runLocal(t: TestContext, f: ReturnType<typeof fixture>, script: unknown[]) {
    writeFileSync(join(f.directory, "local-script.json"), JSON.stringify(script));
    process.env.PI_SUBAGENT_MODEL = "local/lc-scripted";
    const local = createPersistentChild({ policyId: "lc-local-integration", role: "executor", systemPrompt: "Complete the task and decide whether Cloud reasoning would help.",
        extensions: [join(root, "tests/integration/agents/lc/fixtures/local-scripted.ts")], startupTimeoutMs: 15000, shutdownTimeoutMs: 500 });
    process.env.PI_SUBAGENT_MODEL = "cloud/lc-scripted";
    const events: any[] = [];
    const usage: any[] = [];
    try {
        const result = await local.run({ toolCallId: "local-decision", ordinal: 1, role: "executor", task: "Produce the requested task output",
            toolAccess: "workload", signal: t.signal, metadata: {}, onUsage: value => { usage.push(value); }, onEvent: event => { events.push(event); } },
            { cwd: f.directory, abort() {} } as any);
        return { result, events, usage, requests: f.trace().filter(event => event.type === "request") };
    } finally { await local.close(); }
}

function followUp(previous: any) {
    return { follow_up: { issue_id: previous.details.issue_id, previous_consultation: previous.details.consultation_id } };
}

function success(result: any) { assert.equal(result.isError, false, JSON.stringify(result)); return result; }

function cloudAssignment(request: any) {
    const message = request.messages.find((message: any) => message.role === "user");
    const assignment = JSON.parse(message.content.find((block: any) => block.type === "text").text);
    return { ...assignment, context: JSON.parse(assignment.context) };
}

function pidExited(pid: number) { assert.throws(() => process.kill(pid, 0), /ESRCH/); }

test("Local starts with its complete task and check toolset without starting a Cloud process", async t => {
    const f = fixture(t, () => []);
    await f.emit("session_start");
    assert.deepEqual(new Set(f.active), new Set(LOCAL_TOOLS));
    assert.equal(f.created, 0);
    assert.deepEqual(f.trace(), []);
});

test("question-only help and clarification reuse one real Cloud context and publish exact artifacts without extra model turns", { timeout: 45000 }, async t => {
    const content = "--- original.py\n+++ candidate.py\n@@ -1 +1 @@\n-before\n+after\n";
    const f = fixture(t, directory => {
        writeFileSync(join(directory, "task/input.txt"), "Evidence from a real task MCP process\n");
        return [[step(tool("read", { node: "task", path: join(directory, "task/input.txt") })),
            step(tool("submit_help", report([{ node: "task", name: "fix.patch", content }, { node: "other", name: "notes.txt", content: "Second-node proposal\n" }]))),
            step(tool("submit_help", report())), step(tool("submit_help", report())), step(tool("submit_help", report()))]];
    });
    let result = success(await f.call("FIRST_ISSUE_CONTEXT_SENTINEL"));
    const first = result;
    const requestsAfterFirst = f.trace().filter(event => event.type === "request");
    assert.equal(requestsAfterFirst.length, 2);
    for (let index = 2; index <= 4; index++) result = success(await f.call(`Can you clarify proposal detail ${index}?`, followUp(result)));
    const stale = await f.call("Clarify the first consultation", followUp(first));
    assert.equal(stale.isError, true);
    const requests = f.trace().filter(event => event.type === "request");
    assert.equal(requests.length, 5);
    assert.equal(new Set(requests.map(event => event.pid)).size, 1);
    assert.equal(first.details.specialist.agent_id, result.details.specialist.agent_id);
    assert.match(JSON.stringify(requests[2].messages), /FIRST_ISSUE_CONTEXT_SENTINEL/);
    assert.ok(requests[2].messages.some((message: any) => message.role === "toolResult" && message.toolName === "submit_help"));
    for (const request of requests) assert.deepEqual(new Set(request.tools), new Set(["read", "ls", "find", "grep", "submit_help"]));
    const [artifact, other] = first.details.report.artifacts;
    assert.equal(artifact.node, "task");
    assert.equal(other.node, "other");
    assert.equal(readFileSync(artifact.path, "utf8"), content);
    assert.equal(artifact.bytes, Buffer.byteLength(content));
    assert.equal(artifact.sha256, createHash("sha256").update(content).digest("hex"));
    assert.equal(readFileSync(other.path, "utf8"), "Second-node proposal\n");
    const returned = JSON.parse(first.content[0].text);
    assert.deepEqual(returned.artifacts, first.details.report.artifacts);
    assert.ok(returned.artifacts.every((file: object) => !Object.hasOwn(file, "content")));
    assert.deepEqual(readdirSync(join(f.directory, "task")), ["input.txt"]);
    assert.equal(result.details.organization.cloudTokens, 75);
    assert.equal(result.details.organization.localTokens, 0);
    await delay(50);
    assert.equal(f.trace().filter(event => event.type === "request").length, 5);
    await f.emit("session_shutdown");
    pidExited(requests[0].pid);
    assert.equal(readFileSync(artifact.path, "utf8"), content);
});

test("an unrelated question retains the same task Cloud process and context", { timeout: 45000 }, async t => {
    const f = fixture(t, () => [[step(tool("submit_help", report())), step(tool("submit_help", report()))]]);
    const first = success(await f.call("OLD_ISSUE_CONTEXT_SENTINEL"));
    const oldPid = f.trace().find(event => event.type === "request").pid;
    const second = success(await f.call("NEW_ISSUE_CONTEXT_SENTINEL"));
    const requests = f.trace().filter(event => event.type === "request");
    assert.equal(requests.length, 2);
    assert.equal(first.details.issue_id, second.details.issue_id);
    assert.equal(first.details.specialist.agent_id, second.details.specialist.agent_id);
    assert.equal(requests[0].pid, requests[1].pid);
    process.kill(oldPid, 0);
    assert.match(JSON.stringify(requests[1].messages), /OLD_ISSUE_CONTEXT_SENTINEL/);
    const stale = await f.call("Do not resume a closed issue", followUp(first));
    assert.equal(stale.isError, true);
    assert.equal(f.created, 1);
});

test("mixed handoff and read batches and direct write calls have no effects before a valid submission", { timeout: 30000 }, async t => {
    const f = fixture(t, directory => [
        [step(tool("read", { node: "task", path: join(directory, "task/missing.txt") }), tool("submit_help", report([{ node: "task", name: "mixed.txt", content: "must not publish" }]))),
            step(tool("write", { node: "task", path: join(directory, "task/forbidden.txt"), content: "must not write" })),
            step(tool("publish_help_artifacts", { node: "task", files: [{ name: "hidden.txt", content: "must not publish" }] })),
            step(tool("submit_help", report()))],
    ]);
    const result = success(await f.call("Enforce the Cloud tool boundary"));
    assert.equal(f.trace().filter(event => event.type === "tool" || event.type === "publish" || event.type === "forbidden").length, 0);
    assert.deepEqual(readdirSync(f.artifactRoot), []);
    assert.equal(existsSync(join(f.directory, "task/forbidden.txt")), false);
    assert.equal(f.trace().filter(event => event.type === "request").length, 4);
    const rejected = result.details.specialist.messages.filter((message: any) => message.role === "toolResult" && message.isError);
    assert.equal(rejected.length, 4);
});

test("a plain assistant stop closes the failed issue and a fresh issue can recover", { timeout: 30000 }, async t => {
    const f = fixture(t, () => [[{ content: [{ type: "text", text: "Done" }], stopReason: "stop" }], [step(tool("submit_help", report()))]]);
    const first = await f.call("Do not infer a handoff from assistant prose");
    assert.equal(first.isError, true);
    assert.match(first.content[0].text, /submit_help/);
    pidExited(f.trace().find(event => event.type === "request").pid);
    const stale = await f.call("Do not resume a failed session", followUp(first));
    assert.equal(stale.isError, true);
    success(await f.call("Retry as a new issue with the relevant evidence", { context: "The previous issue returned no valid handoff" }));
    assert.equal(new Set(f.trace().filter(event => event.type === "request").map(event => event.pid)).size, 2);
});

test("invalid submission can be corrected before handoff without publishing files", { timeout: 30000 }, async t => {
    const f = fixture(t, () => [[step(tool("submit_help", report([{ node: "task", name: "../escape.txt", content: "invalid target" }]))),
        step(tool("submit_help", report()))]]);
    const result = success(await f.call("Correct a rejected submission"));
    assert.equal(f.trace().filter(event => event.type === "request").length, 2);
    assert.equal(f.trace().filter(event => event.type === "publish").length, 0);
    assert.deepEqual(readdirSync(f.artifactRoot), []);
    assert.ok(result.details.specialist.messages.some((message: any) => message.role === "toolResult" && message.toolName === "submit_help" && message.isError));
});

test("external cancellation reaches a running Cloud read and closes its process", { timeout: 30000 }, async t => {
    const f = fixture(t, directory => [[step(tool("read", { node: "task", path: join(directory, "task/wait-for-abort") }))]]);
    const cancellation = new AbortController();
    const marker = join(f.directory, "task/wait-for-abort");
    const running = f.call("Wait for cancellation", {}, cancellation.signal);
    for (let index = 0; index < 400 && !existsSync(`${marker}.started`); index++) await delay(25);
    assert.equal(existsSync(`${marker}.started`), true, JSON.stringify(f.trace()));
    cancellation.abort();
    assert.equal((await running).isError, true);
    assert.equal(existsSync(`${marker}.aborted`), true);
    assert.equal(existsSync(`${marker}.completed`), false);
    pidExited(Number(readFileSync(`${marker}.started`, "utf8")));
    await f.emit("agent_settled");
    assert.equal((await f.call("Do not restart after the parent has settled")).isError, true);
    assert.equal(f.created, 1);
});

for (const order of [["write", "consult_cloud"], ["consult_cloud", "write"]]) {
    test(`real Local Pi serializes a mixed ${order.join(" then ")} batch and resumes with both results`, { timeout: 45000 }, async t => {
        const f = fixture(t, () => [[step(tool("submit_help", report()))]]);
        const output = join(f.directory, "task/local-output.txt");
        const calls = {
            write: tool("write", { node: "task", path: output, content: "Local task tool completed\n" }),
            consult_cloud: tool("consult_cloud", { question: "Provide independent advice while preserving Local execution authority" }),
        };
        writeFileSync(join(f.directory, "local-script.json"), JSON.stringify([
            step(...order.map(name => calls[name as keyof typeof calls])),

            { content: [{ type: "text", text: "Local received both tool results" }], stopReason: "stop" },
        ]));
        process.env.PI_SUBAGENT_MODEL = "local/lc-scripted";
        const local = createPersistentChild({ policyId: "lc-local-integration", role: "executor", systemPrompt: "Execute the Local task and assess Cloud advice.",
            extensions: [join(root, "tests/integration/agents/lc/fixtures/local-scripted.ts")], startupTimeoutMs: 15000, shutdownTimeoutMs: 500 });
        process.env.PI_SUBAGENT_MODEL = "cloud/lc-scripted";
        const events: any[] = [];
        try {
            const result = await local.run({ toolCallId: "local-mixed-batch", ordinal: 1, role: "executor", task: "Exercise the mixed consultation batch",
                toolAccess: "workload", signal: t.signal, onUsage() {}, metadata: {}, onEvent: event => { events.push(event); } },
                { cwd: f.directory, abort() {} } as any);
            assert.equal(result.failed, false, JSON.stringify(result));
            assert.equal(result.text, "Local received both tool results");
            assert.equal(readFileSync(output, "utf8"), "Local task tool completed\n");
            const execution = events.filter(event => ["tool_execution_start", "tool_execution_end"].includes(event.type));
            assert.deepEqual(execution.map(event => [event.type, event.toolName]), order.flatMap(name => [
                ["tool_execution_start", name], ["tool_execution_end", name],
            ]));
            assert.ok(execution.filter(event => event.type === "tool_execution_end").every(event => !event.isError));
            const requests = f.trace().filter(event => event.type === "request");
            const localRequests = requests.filter(event => event.role === "local");
            const cloudRequests = requests.filter(event => event.role === "cloud");
            assert.equal(localRequests.length, 2);
            assert.equal(cloudRequests.length, 1);
            assert.notEqual(localRequests[0].pid, cloudRequests[0].pid);
            assert.deepEqual(new Set(localRequests[0].tools), new Set(LOCAL_TOOLS));
            assert.deepEqual(new Set(localRequests[1].tools), new Set(LOCAL_TOOLS));
            const results = localRequests[1].messages.filter((message: any) => message.role === "toolResult");
            assert.deepEqual(results.map((message: any) => message.toolName), order);
            assert.ok(results.every((message: any) => !message.isError));
            const consultation = JSON.parse(results.find((message: any) => message.toolName === "consult_cloud").content[0].text);
            assert.deepEqual(consultation, { issue_id: "issue-1", consultation_id: "consultation-1", ...report() });
        } finally { await local.close(); }
    });
}


test("real Local Pi completes ordinary task work without any Cloud request", { timeout: 45000 }, async t => {
    const f = fixture(t, () => []);
    const output = join(f.directory, "task/local-only.txt");
    const { result, events, requests } = await runLocal(t, f, [
        step(tool("write", { node: "task", path: output, content: "Independent Local output\n" })),
        { content: [{ type: "text", text: "Task output is ready" }], stopReason: "stop" },
    ]);
    assert.equal(result.failed, false, JSON.stringify(result));
    assert.equal(result.text, "Task output is ready");
    assert.equal(readFileSync(output, "utf8"), "Independent Local output\n");
    assert.equal(requests.length, 2); assert.ok(requests.every(event => event.role === "local"));
    for (const request of requests) assert.deepEqual(new Set(request.tools), new Set(LOCAL_TOOLS));
    assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
    assert.ok(events.filter(event => event.type === "tool_execution_end").every(event => !event.isError));
    assert.equal(f.trace().filter(event => event.type === "publish").length, 0);
});

test("real Local Pi may consult Cloud first and then apply its advice using Local task tools", { timeout: 45000 }, async t => {
    const f = fixture(t, () => [[step(tool("submit_help", { ...report(), summary: "CLOUD_ADVICE_SENTINEL" }))]]);
    const output = join(f.directory, "task/consulted.txt");
    const { result, events, requests } = await runLocal(t, f, [
        step(tool("consult_cloud", { question: "Which approach best fits the stated task constraints?" })),
        step(tool("write", { node: "task", path: output, content: "Local applied the reviewed proposal\n" })),

        { content: [{ type: "text", text: "Local completed the task after consultation" }], stopReason: "stop" },
    ]);
    assert.equal(result.failed, false, JSON.stringify(result));
    assert.equal(readFileSync(output, "utf8"), "Local applied the reviewed proposal\n");
    const localRequests = requests.filter(event => event.role === "local");
    const cloudRequests = requests.filter(event => event.role === "cloud");
    assert.equal(localRequests.length, 3); assert.equal(cloudRequests.length, 1);
    assert.equal(requests[0].role, "local");
    assert.deepEqual(new Set(localRequests[0].tools), new Set(LOCAL_TOOLS));
    assert.match(JSON.stringify(localRequests[1].messages), /CLOUD_ADVICE_SENTINEL/);
    const completed = events.filter(event => event.type === "tool_execution_end");
    assert.deepEqual(completed.map(event => event.toolName), ["consult_cloud", "write"]);
    assert.ok(completed.every(event => !event.isError));
    assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
});

for (const shape of ["thinking", "text", "mixed", "empty", "tool_call", "partial_tool_call"]) {
    test(`real Local Pi requires Cloud review for ${shape} length and supplies it to the immediate next request`, { timeout: 45000 }, async t => {
        const f = fixture(t, () => [[step(tool("submit_help", { ...report(), summary: "AUTOMATIC_REVIEW_SENTINEL" }))]]);
        const output = join(f.directory, "task/recovered.txt");
        const forbidden = join(f.directory, "task/truncated-command-executed.txt");
        const content: any[] = shape === "thinking" ? [{ type: "thinking", thinking: "UNFINISHED_THINKING_SENTINEL" }]
            : shape === "text" ? [{ type: "text", text: "UNFINISHED_TEXT_SENTINEL" }]
            : shape === "mixed" ? [{ type: "thinking", thinking: "UNFINISHED_THINKING_SENTINEL" }, { type: "text", text: "UNFINISHED_TEXT_SENTINEL" }]
            : shape === "tool_call" ? [tool("bash", { node: "task", command: `touch '${forbidden}'` })]
            : shape === "partial_tool_call" ? [tool("bash", { node: "task", command: `touch '${forbidden}'; printf '` })] : [];
        const { result, events, usage, requests } = await runLocal(t, f, [
            { content, stopReason: "length", usage: { output: 8192, totalTokens: 8204 } },
            step(tool("write", { node: "task", path: output, content: "Recovered task output\n" })),

            { content: [{ type: "text", text: "Task completed after automatic Cloud review" }], stopReason: "stop" },
        ]);
        assert.equal(result.failed, false, JSON.stringify(result));
        assert.equal(result.text, "Task completed after automatic Cloud review");
        assert.equal(readFileSync(output, "utf8"), "Recovered task output\n");
        assert.equal(existsSync(forbidden), false);
        assert.equal(f.trace().filter(event => event.type === "tool" && event.name === "bash").length, 0);
        const localRequests = requests.filter(event => event.role === "local");
        const cloudRequests = requests.filter(event => event.role === "cloud");
        assert.equal(localRequests.length, 3); assert.equal(cloudRequests.length, 1);
        assert.equal(new Set(localRequests.map(event => event.pid)).size, 1);
        assert.deepEqual(requests.map(event => event.role), ["local", "cloud", "local", "local"]);
        assert.match(JSON.stringify(localRequests[1].messages), /AUTOMATIC_REVIEW_SENTINEL/);
        const assignment = cloudAssignment(cloudRequests[0]);
        assert.match(assignment.question, /output limit/);
        assert.equal(assignment.task_instruction, "Produce the requested task output");
        assert.deepEqual(assignment.context.unfinished_response, content);
        const review = events.find(event => event.type === "message_end" && event.message?.customType === "agbench.lc.review");
        assert.ok(review, "The automatic Cloud review must remain visible in the execution trace");
        assert.equal(review.message.details.reason, "output_limit");
        assert.equal(review.message.details.trigger, "output_limit");
        assert.equal(review.message.details.result.isError, false);
        assert.equal(review.message.details.result.details.organization.localTokens, 8204);
        assert.equal(review.message.details.result.details.organization.cloudTokens, 15);
        assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
        assert.equal(result.details.usage.output, 8198);
        assert.equal(usage.reduce((total, value) => total + value.output, 0), 8198);
        pidExited(cloudRequests[0].pid);
    });
}

for (const withToolCall of [false, true]) {
    test(`real Local Pi compacts near-full context after mandatory review for ${withToolCall ? "tool-call" : "text"} length before resuming`, { timeout: 45000 }, async t => {
        const f = fixture(t, directory => {
            writeFileSync(join(directory, "task/older.txt"), "OLD_CONTEXT_SENTINEL " + "a".repeat(12000));
            writeFileSync(join(directory, "task/recent.txt"), "RECENT_CONTEXT_SENTINEL " + "b".repeat(12000));
            return [[{ ...step(tool("submit_help", { ...report(), summary: "COMPACTION_REVIEW_SENTINEL" })), waitForCompaction: true }]];
        }, true, false, withToolCall ? "cloud_first" : "compaction_first");
        const output = join(f.directory, "task/after-compaction.txt");
        const forbidden = join(f.directory, "task/truncated-executed.txt");
        const content = withToolCall ? [tool("bash", { node: "task", command: `touch '${forbidden}'` })]
            : [{ type: "text", text: "UNFINISHED_NEAR_LIMIT_SENTINEL" }];
        const { result, events, requests } = await runLocal(t, f, [
            step(tool("read", { node: "task", path: join(f.directory, "task/older.txt") })),
            step(tool("read", { node: "task", path: join(f.directory, "task/recent.txt") })),
            { content, stopReason: "length", usage: { input: 8190, output: 1, cacheRead: 0, totalTokens: 8191 } },
            step(tool("write", { node: "task", path: output, content: "Recovered after compaction\n" })),

            { content: [{ type: "text", text: "Completed after review and compaction" }], stopReason: "stop" },
        ]);
        assert.equal(result.failed, false, JSON.stringify({ stopReason: result.details.stopReason, error: result.details.errorMessage,
            compactions: events.filter(event => event.type === "compaction_end"),
            requests: requests.map(event => ({ role: event.role, kind: event.kind, ordinal: event.ordinal })) }));
        const compactions = events.filter(event => event.type === "compaction_end");
        assert.equal(compactions.length, 1, "The near-full length response must reach Pi's compaction boundary exactly once");
        assert.equal(compactions[0].aborted, false);
        assert.ok(compactions[0].result, compactions[0].errorMessage);
        assert.ok(compactions[0].result.estimatedTokensAfter < compactions[0].result.tokensBefore);
        const localRequests = requests.filter(event => event.role === "local" && event.kind !== "compaction");
        const summaries = requests.filter(event => event.kind === "compaction");
        const cloudRequests = requests.filter(event => event.role === "cloud");
        assert.equal(summaries.length, 1); assert.equal(cloudRequests.length, 1); assert.equal(localRequests.length, 5);
        assert.equal(requests.filter(event => event.kind === "compaction").length, 1);
        const sequence = f.trace();
        const compactStart = sequence.findIndex(event => event.type === "request" && event.kind === "compaction");
        const compactEnd = sequence.findIndex(event => event.type === "response" && event.kind === "compaction");
        const cloudEnd = sequence.findIndex(event => event.type === "response" && event.role === "cloud");
        const resumed = sequence.findIndex(event => event.type === "request" && event.role === "local" && event.ordinal === 3 && event.kind === "assistant");
        assert.ok(compactStart < cloudEnd, "Cloud review must remain pending when compaction starts");
        assert.ok(resumed > compactEnd && resumed > cloudEnd, "Local must wait for both operations");
        assert.equal(cloudEnd < compactEnd, withToolCall, "Exercise both completion orders");
        assert.match(JSON.stringify(localRequests[3].messages), /COMPACTED_CONTEXT_SENTINEL/);
        assert.match(JSON.stringify(localRequests[3].messages), /COMPACTION_REVIEW_SENTINEL/);
        assert.equal(readFileSync(output, "utf8"), "Recovered after compaction\n");
        assert.equal(existsSync(forbidden), false);
        assert.equal(f.trace().filter(event => event.type === "tool" && event.name === "bash").length, 0);
        assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
        assert.equal(result.text, "Completed after review and compaction");
        pidExited(cloudRequests[0].pid);
    });
}

test("failed native compaction ends recovery without repeating Local requests or Cloud review", { timeout: 45000 }, async t => {
    const f = fixture(t, directory => {
        writeFileSync(join(directory, "task/older.txt"), "a".repeat(12000));
        writeFileSync(join(directory, "task/recent.txt"), "b".repeat(12000));
        return [[step(tool("submit_help", report()))]];
    }, true, true);
    const { events, requests } = await runLocal(t, f, [
        step(tool("read", { node: "task", path: join(f.directory, "task/older.txt") })),
        step(tool("read", { node: "task", path: join(f.directory, "task/recent.txt") })),
        { content: [{ type: "text", text: "Unfinished response with no context space" }], stopReason: "length",
            usage: { input: 8190, output: 1, cacheRead: 0, totalTokens: 8191 } },
        { content: [{ type: "text", text: "This continuation must never be requested" }], stopReason: "stop" },
    ]);
    assert.deepEqual(requests.slice(0, 3).map(event => event.kind), ["assistant", "assistant", "assistant"]);
    assert.ok(requests.slice(3).every(event => event.role === "cloud" || event.kind === "compaction"));
    assert.ok(requests.filter(event => event.role === "cloud").length <= 1);
    const compactions = events.filter(event => event.type === "compaction_end");
    assert.equal(compactions.length, 1); assert.equal(compactions[0].willRetry, false);
    assert.match(compactions[0].errorMessage, /scripted compaction failure/);
    assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
    for (const request of requests.filter(event => event.role === "cloud")) pidExited(request.pid);
});

for (const failed of [false, true]) {
    test(`real execution-time check ${failed ? "failure receives Cloud review and blocks same-batch writes" : "success preserves zero-Cloud completion"}`, { timeout: 45000 }, async t => {
        const f = fixture(t, () => failed ? [[step(tool("submit_help", { ...report(), summary: "CHECK_REVIEW_SENTINEL" }))]] : []);
        const output = join(f.directory, "task/after-check.txt");
        const command = `printf 'ACTUAL_CHECK_OUTPUT_SENTINEL\\n'; exit ${failed ? 7 : 0}`;
        const { result, events, requests } = await runLocal(t, f, [
            step(tool("run_check", { node: "task", command }), tool("write", { node: "task", path: output, content: "Same-batch task output" })),
            { content: [{ type: "text", text: "Checked the execution result" }], stopReason: "stop" },
        ]);
        assert.equal(result.failed, false, JSON.stringify(result));
        assert.equal(existsSync(output), !failed);
        const check = events.find(event => event.type === "tool_execution_end" && event.toolName === "run_check");
        assert.equal(check.result.details.check.status, failed ? "failed" : "passed");
        assert.match(check.result.details.check.output, /ACTUAL_CHECK_OUTPUT_SENTINEL/);
        const cloudRequests = requests.filter(event => event.role === "cloud");
        const localRequests = requests.filter(event => event.role === "local");
        assert.equal(cloudRequests.length, failed ? 1 : 0);
        assert.equal(localRequests.length, 2);
        if (failed) {
            const assignment = cloudAssignment(cloudRequests[0]);
            assert.match(assignment.question, /execution-time check failed/);
            assert.deepEqual(assignment.context.check, check.result.details.check);
            assert.equal(assignment.context.check.status, "failed");
            assert.match(JSON.stringify(localRequests[1].messages), /CHECK_REVIEW_SENTINEL/);
            assert.equal(check.result.details.review.isError, false);
            assert.equal(check.result.details.review.details.trigger, "check_failed");
            pidExited(cloudRequests[0].pid);
        }
    });
}

test("real semantic failure report includes the latest successful command observation in Cloud review", { timeout: 45000 }, async t => {
    const f = fixture(t, () => [[step(tool("submit_help", { ...report(), summary: "SEMANTIC_REVIEW_SENTINEL" }))]]);
    const forbidden = join(f.directory, "task/stale-following-action.txt");
    const { result, requests } = await runLocal(t, f, [
        step(tool("bash", { node: "task", command: "printf 'SEMANTIC_OBSERVATION_SENTINEL: expected 2, received 3\\n'" })),
        step(tool("report_check", { status: "failed", summary: "The command succeeded but its output violates the expected invariant" }),
            tool("write", { node: "task", path: forbidden, content: "Stale action" })),

        { content: [{ type: "text", text: "Local received semantic diagnosis" }], stopReason: "stop" },
    ]);
    assert.equal(result.failed, false, JSON.stringify(result));
    assert.equal(existsSync(forbidden), false);
    const cloud = requests.filter(event => event.role === "cloud");
    assert.equal(cloud.length, 1);
    assert.match(JSON.stringify(cloud[0].messages), /SEMANTIC_OBSERVATION_SENTINEL/);
    assert.match(JSON.stringify(requests.filter(event => event.role === "local")[2].messages), /SEMANTIC_REVIEW_SENTINEL/);
});

test("failed mandatory Cloud review terminates the real Local Pi run before another model request", { timeout: 45000 }, async t => {
    const f = fixture(t, () => [[{ content: [{ type: "text", text: "No valid handoff" }], stopReason: "stop" }]]);
    const { result, events, requests } = await runLocal(t, f, [
        { content: [{ type: "text", text: "Truncated Local answer" }], stopReason: "length", usage: { output: 8192 } },
        { content: [{ type: "text", text: "This response must never be requested" }], stopReason: "stop" },
    ]);
    assert.deepEqual(requests.map(event => event.role), ["local", "cloud"]);
    const review = events.find(event => event.type === "message_end" && event.message?.customType === "agbench.lc.review");
    assert.ok(review); assert.equal(review.message.details.result.isError, true);
    assert.match(review.message.content, /cannot resume/);
    const record = result.details.stderr.split("\n").filter(Boolean).map((line: string) => { try { return JSON.parse(line); } catch { return {}; } })
        .find((event: any) => event.type === "agbench.lc.review" && event.event === "finished");
    assert.ok(record); assert.equal(record.isError, true); assert.match(JSON.stringify(record.error), /submit_help/);
    assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
    pidExited(requests[1].pid);
});

for (const stopReason of ["error", "aborted"]) {
    test(`real Local Pi preserves terminal ${stopReason} without requesting Cloud review`, { timeout: 30000 }, async t => {
        const f = fixture(t, () => []);
        const { result, events, requests } = await runLocal(t, f, [
            { content: [], stopReason, errorMessage: "400 fixture terminal provider response" },
        ]);
        assert.equal(result.details.stopReason, stopReason);
        assert.equal(requests.length, 1); assert.equal(requests[0].role, "local");
        assert.equal(events.filter(event => event.type === "message_end" && event.message?.customType === "agbench.lc.review").length, 0);
        assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
    });
}

test("optional pre-delivery consultation reuses Cloud history and then permits direct completion", { timeout: 45000 }, async t => {
    const f = fixture(t, () => [[step(tool("submit_help", report())), step(tool("submit_help", report()))]]);
    const output = join(f.directory, "task/delivered.txt");
    const { result, requests, events } = await runLocal(t, f, [
        step(tool("consult_cloud", { question: "INITIAL_QUESTION_SENTINEL" })),
        step(tool("write", { node: "task", path: output, content: "Local output" })),
        step(tool("consult_cloud", { question: "Check the remaining uncertainty before delivery" })),
        { content: [{ type: "text", text: "Final delivery" }], stopReason: "stop" },
    ]);
    assert.equal(result.failed, false, JSON.stringify(result));
    assert.equal(result.text, "Final delivery");
    assert.equal(readFileSync(output, "utf8"), "Local output");
    const cloud = requests.filter(event => event.role === "cloud");
    assert.equal(cloud.length, 2);
    assert.equal(requests.filter(event => event.role === "local").length, 4);
    assert.equal(new Set(cloud.map(event => event.pid)).size, 1);
    assert.match(JSON.stringify(cloud[1].messages), /INITIAL_QUESTION_SENTINEL/);
    assert.match(JSON.stringify(cloud[1].messages), /Local output/);
    const completed = events.filter(event => event.type === "tool_execution_end");
    assert.deepEqual(completed.map(event => event.toolName), ["consult_cloud", "write", "consult_cloud"]);
    assert.ok(completed.every(event => !event.isError));
    assert.equal(events.filter(event => event.type === "agent_settled").length, 1);
    assert.equal(events.filter(event => event.message?.customType === "agbench.lc.finish_required").length, 0);
    pidExited(cloud[0].pid);
});
