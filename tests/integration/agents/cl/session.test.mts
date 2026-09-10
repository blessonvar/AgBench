import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import test, { type TestContext } from "node:test";
import { registerCloudLocal } from "../../../../agents/cl/controller.ts";
import { createPersistentChild } from "../../../../runtime/pi/persistent-child.ts";

const root = fileURLToPath(new URL("../../../../", import.meta.url));
const tool = (name: string, args: unknown, id = name) => ({ type: "toolCall", id, name, arguments: args });
const step = (...content: unknown[]) => ({ content });
const report = (path?: string) => ({ status: "completed", summary: "Stage completed", artifacts: path ? [{ node: "task", path }] : [], evidence: [], unresolved: [] });

function fixture(t: TestContext, scriptFor: (directory: string) => unknown[]) {
    const directory = mkdtempSync(join(tmpdir(), "agbench-cl-session-"));
    const script = join(directory, "script.json");
    const trace = join(directory, "trace.jsonl");
    const config = join(directory, "mcp.json");
    writeFileSync(script, JSON.stringify(scriptFor(directory)));
    writeFileSync(trace, "");
    writeFileSync(config, JSON.stringify({ schema_version: 2, tools: ["read", "bash", "edit", "write", "grep", "find", "ls"],
        gateway: { transport: "unix", socket: "/not-used/fixture.sock", token: "fixture" }, nodes: [{ id: "task", description: "Fixture task node" }] }));
    const env: Record<string, string | undefined> = {
        PI_SUBAGENT_MODEL: "local/cl-scripted", PI_SUBAGENT_THINKING: "off", PI_OFFLINE: "1",
        PI_CODING_AGENT_DIR: join(directory, "pi-home"), AGBENCH_MCP_EXTENSION_FILE: undefined,
        AGBENCH_SUBAGENT_EVENT_FD: undefined, AGBENCH_MCP_NODES_FILE: config,
        AGBENCH_CL_TEST_SCRIPT: script, AGBENCH_CL_TEST_TRACE: trace,
    };
    const previous = Object.fromEntries(Object.keys(env).map((key) => [key, process.env[key]]));
    for (const [key, value] of Object.entries(env)) { if (value === undefined) delete process.env[key]; else process.env[key] = value; }
    const child = createPersistentChild({ policyId: "cl-integration", role: "executor", systemPrompt: "Complete the execution stage, then hand off using report_stage.",
        extensions: [join(root, "tests/integration/agents/cl/fixtures/scripted.ts"), join(root, "agents/cl/executor.ts")],
        startupTimeoutMs: 15000, shutdownTimeoutMs: 500,
    });
    const handlers = new Map<string, Function[]>();
    let execute: any;
    let active: string[] = [];
    const pi: any = {
        on(name: string, handler: Function) { handlers.set(name, [...(handlers.get(name) ?? []), handler]); },
        registerTool(value: unknown) { execute = value; },
        setActiveTools(names: string[]) { active = names; },
    };
    registerCloudLocal(pi, child, "Cloud fixture", { AGBENCH_MCP_NODES_FILE: config });
    const emit = async (name: string, event: unknown = {}) => { for (const handler of handlers.get(name) ?? []) await handler(event, { cwd: directory, abort() {} }); };
    t.after(async () => {
        await emit("session_shutdown");
        for (const [key, value] of Object.entries(previous)) { if (value === undefined) delete process.env[key]; else process.env[key] = value; }
        rmSync(directory, { recursive: true, force: true });
    });
    let sequence = 0;
    return {
        directory, emit, get active() { return active; },
        trace: () => readFileSync(trace, "utf8").split("\n").filter(Boolean).map((line) => JSON.parse(line)),
        call: (goal: string, signal?: AbortSignal) => execute.execute(`cloud-${++sequence}`, {
            goal, input_refs: [], instructions: "", output_contract: `Modify and check stage artifacts only inside ${directory}`,
        }, signal, undefined, { cwd: directory, abort() {} }),
    };
}

test("Cloud stages reuse one real Pi process and context,and report preserves tool results without another request", { timeout: 30000 }, async (t) => {
    const f = fixture(t, (directory) => {
        const first = join(directory, "first.txt"), second = join(directory, "second.txt");
        return [step(tool("write", { node: "task", path: first, content: "stage-one-artifact" })),
            step(tool("report_stage", report(first))),
            step(tool("read", { node: "task", path: first })),
            step(tool("write", { node: "task", path: second, content: "stage-two-artifact" })),
            step(tool("report_stage", report(second)))];
    });
    await f.emit("session_start");
    assert.deepEqual(f.active, ["read", "ls", "find", "grep", "execute_local"]);
    const first = await f.call("FIRST_STAGE_CONTEXT_SENTINEL");
    assert.equal(first.isError, false, JSON.stringify(first));
    assert.equal(f.trace().filter((event) => event.type === "request").length, 2);
    const second = await f.call("Continue the second stage using the first stage records");
    assert.equal(second.isError, false, JSON.stringify(second));
    assert.equal(first.details.executor.agent_id, second.details.executor.agent_id);
    const requests = f.trace().filter((event) => event.type === "request");
    assert.equal(requests.length, 5);
    assert.equal(new Set(requests.map((event) => event.pid)).size, 1);
    assert.match(JSON.stringify(requests[2].messages), /FIRST_STAGE_CONTEXT_SENTINEL/);
    assert.ok(requests[2].messages.some((message: any) => message.role === "toolResult" && message.toolName === "report_stage"));
    assert.ok(second.details.executor.messages.some((message: any) => message.role === "toolResult" && message.toolName === "report_stage"));
    for (const request of requests) assert.deepEqual(new Set(request.tools), new Set(["read", "bash", "edit", "write", "grep", "find", "ls", "report_stage"]));
    const reference = second.details.report.artifacts[0];
    assert.equal(reference.node, "task");
    assert.equal(readFileSync(reference.path, "utf8"), "stage-two-artifact");
    assert.ok(f.trace().some((event) => event.type === "tool" && event.name === "read"));
    assert.equal(second.details.organization.localTokens, 75);
    await delay(50);
    assert.equal(f.trace().filter((event) => event.type === "request").length, 5);
});

test("mixed report and write batch has no file effects,then a standalone report settles normally", { timeout: 30000 }, async (t) => {
    const f = fixture(t, (directory) => [
        step(tool("write", { node: "task", path: join(directory, "forbidden.txt"), content: "must not be written" }), tool("report_stage", report())),
        step(tool("report_stage", report())),
    ]);
    const result = await f.call("Check the handoff boundary for mixed batches");
    assert.equal(result.isError, false, JSON.stringify(result));
    assert.equal(existsSync(join(f.directory, "forbidden.txt")), false);
    assert.equal(f.trace().filter((event) => event.type === "tool").length, 0);
    assert.equal(f.trace().filter((event) => event.type === "request").length, 2);
    const rejected = result.details.executor.messages.filter((message: any) => message.role === "toolResult" && message.isError);
    assert.equal(rejected.length, 2);
    assert.ok(rejected.every((message: any) => JSON.stringify(message.content).includes("exactly one tool call")));
});

test("assistant prose alone fails the stage protocol and the same executor accepts a later handoff", { timeout: 30000 }, async (t) => {
    const f = fixture(t, () => [{ content: [{ type: "text", text: "Done" }], stopReason: "stop" }, step(tool("report_stage", report()))]);
    const first = await f.call("Do not treat an assistant stop without a report as completion");
    assert.equal(first.isError, true);
    assert.match(first.content[0].text, /without report_stage/);
    const second = await f.call("Continue the same session and submit a stage report");
    assert.equal(second.isError, false, JSON.stringify(second));
    assert.equal(new Set(f.trace().filter((event) => event.type === "request").map((event) => event.pid)).size, 1);
});

test("external cancellation reaches the running Local tool and permanently closes its process", { timeout: 30000 }, async (t) => {
    const f = fixture(t, (directory) => [step(tool("bash", { node: "task", path: join(directory, "waiting"), command: "wait-for-abort" }))]);
    const cancellation = new AbortController();
    const running = f.call("Wait for external cancellation", cancellation.signal);
    for (let i = 0; i < 300 && !existsSync(join(f.directory, "waiting.started")); i++) await delay(25);
    assert.equal(existsSync(join(f.directory, "waiting.started")), true, JSON.stringify(f.trace()));
    cancellation.abort();
    const result = await running;
    assert.equal(result.isError, true);
    assert.equal(existsSync(join(f.directory, "waiting.aborted")), true);
    assert.equal(existsSync(join(f.directory, "waiting.completed")), false);
    const pid = Number(readFileSync(join(f.directory, "waiting.started"), "utf8"));
    assert.throws(() => process.kill(pid, 0), /ESRCH/);
    assert.equal((await f.call("Do not silently replace the executor after cancellation")).isError, true);
});
