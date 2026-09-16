import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import registerCloudSpecialist from "../../../../../agents/lc/specialist.ts";
import { HELP_REPORT_TYPE, helpReportFromEvent, type HelpSubmission } from "../../../../../agents/lc/contract.ts";

const readTools = ["read", "ls", "find", "grep"];
const nodes = new Set(["task"]);
const submission = (extra = {}): HelpSubmission => ({ status: "proposal_ready", summary: "Use the candidate patch", artifacts: [], evidence: [], next_actions: ["Apply and check the patch"], unresolved: [], ...extra });
const receipt = (file: HelpSubmission["artifacts"][number]) => ({ node: file.node, name: file.name, path: `/tmp/help/batch/${file.name}`,
    bytes: Buffer.byteLength(file.content), sha256: createHash("sha256").update(file.content).digest("hex") });

function fixture(options: { available?: string[]; publish?: (files: HelpSubmission["artifacts"], signal?: AbortSignal) => Promise<any[]> } = {}) {
    const handlers = new Map<string, Function>();
    let active: string[] = [];
    let tool: any;
    const publications: HelpSubmission["artifacts"][] = [];
    const publish = options.publish ?? (async (files) => { publications.push(files); return files.map(receipt); });
    const available = options.available ?? [...readTools, "bash", "edit", "write", "consult_cloud", "publish_help_artifacts", "unknown"];
    const pi = {
        on: (name: string, handler: Function) => handlers.set(name, handler),
        registerTool: (value: any) => { tool = value; },
        getAllTools: () => [...available, "submit_help"].map((name) => ({ name })),
        setActiveTools: (names: string[]) => { active = names; },
    };
    registerCloudSpecialist(pi as any, nodes, publish);
    const emit = (name: string, event: unknown = {}) => handlers.get(name)?.(event);
    const assistant = (...tools: string[]) => emit("message_end", { message: {
        role: "assistant", content: tools.map((name, index) => ({ type: "toolCall", id: `tool-${index}`, name, arguments: {} })),
    } });
    return { emit, assistant, publications, get active() { return active; }, get tool() { return tool; } };
}

test("Cloud exposes only read tools and submit_help and blocks hidden mutation or delegation tools", () => {
    const f = fixture();
    f.emit("session_start");
    assert.deepEqual(f.active, [...readTools, "submit_help"]);
    for (const toolName of [...readTools, "submit_help"]) assert.equal(f.emit("tool_call", { toolName }), undefined);
    for (const toolName of ["bash", "write", "edit", "consult_cloud", "publish_help_artifacts", "execute_local", "unknown"]) {
        assert.equal(f.emit("tool_call", { toolName }).block, true);
    }
    assert.equal(f.tool.executionMode, "sequential");
});

test("missing read tools fail closed at session startup", () => {
    const f = fixture({ available: readTools.filter((tool) => tool !== "grep") });
    assert.throws(() => f.emit("session_start"), /missing read tools: grep/);
    assert.deepEqual(f.active, []);
});

test("standalone submission publishes exact files and returns only receipts before terminating", async () => {
    const f = fixture();
    const params = submission({ artifacts: [{ node: "task", name: "fix.patch", content: "--- old\n+++ new\n" }] });
    const result = await f.tool.execute("help-1", params);
    assert.deepEqual(f.publications, [params.artifacts]);
    assert.equal(result.terminate, true);
    assert.equal(result.details.type, HELP_REPORT_TYPE);
    const report = helpReportFromEvent({ type: "tool_execution_end", toolName: "submit_help", isError: false, result }, nodes)!;
    assert.deepEqual(report.artifacts, params.artifacts.map(receipt));
    assert.equal(Object.hasOwn(report.artifacts[0], "content"), false);
    for (const toolName of [...readTools, "submit_help", "bash"]) assert.equal(f.emit("tool_call", { toolName }).terminate, true);
    await assert.rejects(f.tool.execute("duplicate", params), /already handed/);
});

test("the next consultation resets the handoff guard in the same Cloud session", async () => {
    const f = fixture();
    await f.tool.execute("first", submission());
    f.emit("before_agent_start");
    assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
    const result = await f.tool.execute("second", submission({ status: "needs_evidence", next_actions: ["Run the parser and provide its exit status"] }));
    assert.equal(result.details.report.status, "needs_evidence");
    assert.equal(result.terminate, true);
});

test("invalid submission is rejected before publication and leaves correction available", async () => {
    const f = fixture();
    await assert.rejects(f.tool.execute("bad", submission({ artifacts: [{ node: "unknown", name: "x.py", content: "x" }] })), /Unknown task node/);
    assert.equal(f.publications.length, 0);
    assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
    assert.equal((await f.tool.execute("corrected", submission())).terminate, true);
});

test("publication failure or invalid receipts do not hand control back to Local", async () => {
    let attempts = 0;
    const f = fixture({ publish: async () => { attempts++; if (attempts === 1) throw new Error("Gateway unavailable"); return attempts === 2 ? [{ node: "unknown" }] : []; } });
    await assert.rejects(f.tool.execute("failed", submission()), /Gateway unavailable/);
    assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
    await assert.rejects(f.tool.execute("bad-receipt", submission()), /Invalid published help report/);
    assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
    assert.equal((await f.tool.execute("recovered", submission())).terminate, true);
});

test("a mixed submission batch is entirely blocked before reads or publication", async () => {
    for (const names of [["read", "submit_help"], ["submit_help", "grep"], ["submit_help", "submit_help"], ["publish_help_artifacts", "submit_help"]]) {
        const f = fixture();
        f.assistant(...names);
        for (const toolName of names) assert.equal(f.emit("tool_call", { toolName }).block, true);
        await assert.rejects(f.tool.execute("mixed", submission()), /alone/);
        assert.equal(f.publications.length, 0);
        f.emit("message_end", { message: { role: "toolResult", content: [] } });
        assert.equal(f.emit("tool_call", { toolName: "read" }).block, true);
        f.assistant("read");
        assert.equal(f.emit("tool_call", { toolName: "read" }), undefined);
        f.assistant("submit_help");
        assert.equal((await f.tool.execute("corrected", submission())).terminate, true);
    }
});

test("cancellation before or during publication cannot produce a successful handoff", async () => {
    const before = new AbortController();
    before.abort(new Error("Canceled before publish"));
    const f = fixture();
    await assert.rejects(f.tool.execute("before", submission(), before.signal), /Canceled before publish/);
    assert.equal(f.publications.length, 0);
    const during = new AbortController();
    const g = fixture({ publish: async (_files, signal) => { assert.equal(signal, during.signal); during.abort(new Error("Canceled while publishing")); return []; } });
    await assert.rejects(g.tool.execute("during", submission(), during.signal), /Canceled while publishing/);
    assert.equal(g.emit("tool_call", { toolName: "read" }), undefined);
});

test("publication keeps other tools and duplicate submissions blocked until it settles", async () => {
    let release!: () => void;
    const f = fixture({ publish: () => new Promise(resolve => { release = () => resolve([]); }) });
    const pending = f.tool.execute("first", submission());
    assert.equal(f.emit("tool_call", { toolName: "read" }).block, true);
    await assert.rejects(f.tool.execute("second", submission()), /already being published/);
    release();
    assert.equal((await pending).terminate, true);
});

test("each consultation accepts a normal handoff without a completion decision", async () => {
    const f = fixture();
    for (let turn = 0; turn < 2; turn++) {
        f.emit("before_agent_start", { prompt: "Inspect the remaining uncertainty" });
        const result = await f.tool.execute(`help-${turn}`, submission());
        assert.equal(result.terminate, true);
        assert.equal(Object.hasOwn(result.details.report, "completion_decision"), false);
    }
    assert.equal(f.publications.length, 2);
});
