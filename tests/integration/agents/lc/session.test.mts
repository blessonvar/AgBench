import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import test, { type TestContext } from "node:test";
import { registerLocalCloud } from "../../../../agents/lc/controller.ts";
import { createPersistentChild } from "../../../../runtime/pi/persistent-child.ts";

const root = fileURLToPath(new URL("../../../../", import.meta.url));
const tools = ["read", "bash", "edit", "write", "grep", "find", "ls"];
const tool = (name: string, args: unknown, id = name) => ({ type: "toolCall", id, name, arguments: args });
const step = (...content: unknown[]) => ({ content });
const report = (artifacts: unknown[] = []) => ({ status: "proposal_ready", summary: "Candidate ready for Local checks", artifacts, evidence: [], next_actions: ["Inspect and check the proposal"], unresolved: [] });

function fixture(t: TestContext, scriptsFor: (directory: string) => unknown[][]) {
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
        AGBENCH_LC_TEST_WORKSPACES: JSON.stringify(workspaces), AGBENCH_LC_TEST_ARTIFACT_ROOT: artifactRoot,
    };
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
        registerTool(value: unknown) { consult = value; },
        getAllTools() { return [...tools, "publish_help_artifacts", "consult_cloud"].map(name => ({ name })); },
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
        call: (goal: string, extra: object = {}, signal?: AbortSignal) => consult.execute(`local-${++sequence}`, {
            reason: "difficult_problem", goal, input_refs: [], observations: [], constraints: "Preserve task inputs",
            output_contract: "Provide a candidate and Local check instructions", ...extra,
        }, signal, undefined, { cwd: directory, abort() {} }),
    };
}

function followUp(previous: any, evidence: string) {
    return { follow_up: { issue_id: previous.details.issue_id, previous_consultation: previous.details.consultation_id,
        actions_taken: ["Checked the previous proposal"], new_evidence: [evidence] } };
}

function success(result: any) { assert.equal(result.isError, false, JSON.stringify(result)); return result; }

function pidExited(pid: number) { assert.throws(() => process.kill(pid, 0), /ESRCH/); }

test("Local can finish without starting a Cloud process", async t => {
    const f = fixture(t, () => []);
    await f.emit("session_start");
    assert.deepEqual(new Set(f.active), new Set([...tools, "consult_cloud"]));
    assert.equal(f.created, 0);
    assert.deepEqual(f.trace(), []);
});

test("four consultations reuse one real Cloud context and publish exact multi-node artifacts without extra model turns", { timeout: 45000 }, async t => {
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
    for (let index = 2; index <= 4; index++) result = success(await f.call(`Follow-up ${index}`, followUp(result, `New observation ${index}`)));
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

test("an unrelated issue closes the previous Cloud process and starts fresh context", { timeout: 45000 }, async t => {
    const f = fixture(t, () => [[step(tool("submit_help", report()))], [step(tool("submit_help", report()))]]);
    const first = success(await f.call("OLD_ISSUE_CONTEXT_SENTINEL"));
    const oldPid = f.trace().find(event => event.type === "request").pid;
    const second = success(await f.call("NEW_ISSUE_CONTEXT_SENTINEL"));
    const requests = f.trace().filter(event => event.type === "request");
    assert.equal(requests.length, 2);
    assert.notEqual(first.details.issue_id, second.details.issue_id);
    assert.notEqual(first.details.specialist.agent_id, second.details.specialist.agent_id);
    assert.notEqual(requests[0].pid, requests[1].pid);
    pidExited(oldPid);
    assert.doesNotMatch(JSON.stringify(requests[1].messages), /OLD_ISSUE_CONTEXT_SENTINEL/);
    const stale = await f.call("Do not resume a closed issue", followUp(first, "New evidence on a closed issue"));
    assert.equal(stale.isError, true);
    assert.equal(f.created, 2);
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
    const stale = await f.call("Do not resume a failed session", followUp(first, "No valid handoff was returned"));
    assert.equal(stale.isError, true);
    success(await f.call("Retry as a new issue with the relevant evidence", { observations: ["The previous issue returned no valid handoff"] }));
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
