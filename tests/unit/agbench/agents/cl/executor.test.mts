import assert from "node:assert/strict";
import test from "node:test";
import registerLocalExecutor from "../../../../../agents/cl/executor.ts";
import { stageReportFromEvent } from "../../../../../agents/cl/contract.ts";

const environmentTools = ["read", "bash", "edit", "write", "grep", "find", "ls"];
const nodes = new Set(["task"]);
const report = (extra = {}) => ({ status: "completed", summary: "Stage completed", artifacts: [], evidence: [], unresolved: [], ...extra });

function fixture(available = [...environmentTools, "subagent", "execute_local", "untrusted_tool"]) {
    const handlers = new Map<string, Function>();
    let active: string[] = [];
    let tool: any;
    const pi = {
        on: (name: string, handler: Function) => handlers.set(name, handler),
        registerTool: (value: any) => { tool = value; },
        getAllTools: () => [...available, "report_stage"].map((name) => ({ name })),
        setActiveTools: (names: string[]) => { active = names; },
    };
    registerLocalExecutor(pi as any, nodes);
    const emit = (name: string, event: unknown = {}) => handlers.get(name)?.(event);
    const assistant = (...tools: string[]) => emit("message_end", { message: {
        role: "assistant", content: tools.map((name, index) => ({ type: "toolCall", id: `tool-${index}`, name, arguments: {} })),
    } });
    return { emit, assistant, get active() { return active; }, get tool() { return tool; } };
}

test("Local exposes exactly seven environment tools and report_stage,and blocks recursion", () => {
    const f = fixture();
    f.emit("session_start");
    assert.deepEqual(f.active, [...environmentTools, "report_stage"]);
    for (const toolName of environmentTools) assert.equal(f.emit("tool_call", { toolName }), undefined);
    for (const toolName of ["subagent", "execute_local", "untrusted_tool"]) assert.equal(f.emit("tool_call", { toolName }).block, true);
    assert.equal(f.tool.executionMode, "sequential");
});

test("missing environment tools fail closed instead of silently reducing executor capabilities", () => {
    const f = fixture(environmentTools.filter((tool) => tool !== "write"));
    assert.throws(() => f.emit("session_start"), /missing environment tools: write/);
    assert.deepEqual(f.active, []);
});

test("successful report returns native termination and marker,then blocks every subsequent tool", async () => {
    const f = fixture();
    f.emit("before_agent_start");
    f.assistant("report_stage");
    const result = await f.tool.execute("stage-1", report());
    assert.equal(result.terminate, true);
    assert.deepEqual(stageReportFromEvent({ type: "tool_execution_end", toolName: "report_stage", isError: false, result }, nodes), report());
    for (const toolName of [...environmentTools, "report_stage", "subagent"]) {
        assert.deepEqual(f.emit("tool_call", { toolName }), { block: true, terminate: true, reason: "Stage reported; await the next Cloud assignment." });
    }
    await assert.rejects(f.tool.execute("duplicate", report()), /already handed/);
});

test("next Cloud assignment resets the handoff guard in the same Local extension instance", async () => {
    const f = fixture();
    await f.tool.execute("stage-1", report());
    f.emit("before_agent_start");
    assert.equal(f.emit("tool_call", { toolName: "write" }), undefined);
    const result = await f.tool.execute("stage-2", report({ status: "needs_decision", unresolved: ["Confirm the input format"] }));
    assert.equal(result.details.report.status, "needs_decision");
    assert.equal(result.terminate, true);
});

test("invalid reports do not hand off or block correction within the current stage", async () => {
    const f = fixture();
    await assert.rejects(f.tool.execute("bad", report({ artifacts: [{ node: "unknown", path: "/workspace/x" }] })), /Unknown task node/);
    assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
    const result = await f.tool.execute("corrected", report());
    assert.equal(result.terminate, true);
});

test("a mixed report batch is fully rejected before side effects and can be corrected", async () => {
    for (const names of [["bash", "report_stage"], ["report_stage", "write"], ["report_stage", "report_stage"]]) {
        const f = fixture();
        f.assistant(...names);
        for (const toolName of names) {
            const guard = f.emit("tool_call", { toolName });
            assert.equal(guard.block, true);
            assert.equal(guard.terminate, undefined);
        }
        await assert.rejects(f.tool.execute("mixed", report()), /alone/);
        f.emit("message_end", { message: { role: "toolResult", content: [] } });
        assert.equal(f.emit("tool_call", { toolName: "bash" }).block, true);
        f.assistant("read");
        assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
        f.assistant("report_stage");
        assert.equal((await f.tool.execute("corrected", report())).terminate, true);
    }
});
