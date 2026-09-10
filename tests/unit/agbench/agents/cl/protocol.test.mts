import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import {
    readTaskNodes, STAGE_REPORT_TYPE, stageReportFromEvent, validateAssignment, validateStageReport,
} from "../../../../../agents/cl/contract.ts";

const nodes = new Set(["one", "two"]);
const reference = { node: "one", path: "/workspace/result.txt" };
const assignment = () => ({ goal: "Prepare and check the result", input_refs: [reference], instructions: "", output_contract: "Modify only /workspace/result.txt" });
const report = () => ({ status: "completed", summary: "Stage completed", artifacts: [reference], evidence: [], unresolved: [] });
const event = (details: unknown = { type: STAGE_REPORT_TYPE, schema_version: 1, report: report() }) => ({
    type: "tool_execution_end", toolName: "report_stage", isError: false, result: { details },
});

test("assignment preserves explicit task nodes and accepts empty incremental context", () => {
    const value = assignment();
    value.input_refs.push({ node: "two", path: "/workspace/input.json" });
    assert.deepEqual(validateAssignment(value, nodes), value);
    assert.equal(validateAssignment({ ...value, input_refs: [{ ...reference, path: "/workspace/./result.txt" }] }, nodes).input_refs[0].path, reference.path);
});

test("protocol rejects old Worker fields,missing fields,whitespace goals and oversized context", () => {
    for (const value of [
        { ...assignment(), write: true }, { ...assignment(), dependencies: [] },
        { goal: "Goal only" }, { ...assignment(), goal: "   " },
        { ...assignment(), instructions: "x".repeat(16001) },
        { ...assignment(), input_refs: [{ path: reference.path }] },
    ]) assert.throws(() => validateAssignment(value, nodes));
});

test("references reject unknown nodes,relative paths,traversal and private Verifier paths", () => {
    for (const ref of [
        { ...reference, node: "unknown" },
        ...["result.txt", "C:\\result.txt", "/workspace/../tests/test.sh", "/tests", "/tests/test.sh", "/logs/verifier/reward.txt", "/workspace/a\u0000b"].map((path) => ({ ...reference, path })),
        { ...reference, extra: true },
    ]) {
        assert.throws(() => validateAssignment({ ...assignment(), input_refs: [ref] }, nodes));
        assert.throws(() => validateStageReport({ ...report(), artifacts: [ref] }, nodes));
        assert.throws(() => validateStageReport({ ...report(), evidence: [ref] }, nodes));
    }
    assert.doesNotThrow(() => validateStageReport({ ...report(), evidence: [{ ...reference, path: "/workspace/tests/check.log" }] }, nodes));
});

test("all handoff statuses support observation-only reports without inventing artifacts", () => {
    for (const status of ["completed", "blocked", "needs_decision"]) {
        const value = { ...report(), status, artifacts: [], unresolved: status === "completed" ? [] : ["Cloud must confirm the next step"] };
        assert.deepEqual(validateStageReport(value, nodes), value);
    }
});

test("reports require exact compact structure without coercion or copied large output", () => {
    for (const value of [
        { ...report(), status: "success" }, { ...report(), status: { toString: () => "completed" } },
        { ...report(), result: "Legacy protocol" }, { ...report(), summary: " " },
        { ...report(), unresolved: "Issue" }, { ...report(), unresolved: [" "] },
        { ...report(), evidence: Array(33).fill(reference) },
        { ...report(), unresolved: Array(16).fill("x".repeat(1100)) },
    ]) assert.throws(() => validateStageReport(value, nodes));
});

test("only a successful report_stage result carries a validated handoff marker", () => {
    assert.deepEqual(stageReportFromEvent(event(), nodes), report());
    assert.equal(stageReportFromEvent({ type: "message_end", message: { role: "assistant", content: JSON.stringify(report()) } }, nodes), undefined);
    assert.equal(stageReportFromEvent({ ...event(), toolName: "bash" }, nodes), undefined);
    assert.equal(stageReportFromEvent({ ...event(), isError: true }, nodes), undefined);
    assert.equal(stageReportFromEvent({ ...event(), isError: undefined }, nodes), undefined);
    assert.throws(() => stageReportFromEvent(event({ report: report() }), nodes), /marker/);
    assert.throws(() => stageReportFromEvent(event({ type: STAGE_REPORT_TYPE, schema_version: 2, report: report() }), nodes), /marker/);
    assert.throws(() => stageReportFromEvent(event({ type: STAGE_REPORT_TYPE, schema_version: 1, report: { ...report(), summary: "" } }), nodes), /summary/);
});

test("task node identities come from the current validated runtime configuration", (t) => {
    const directory = mkdtempSync(join(tmpdir(), "agbench-cl-protocol-"));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const file = join(directory, "mcp.json");
    const config = {
        schema_version: 2, tools: ["read"],
        gateway: { transport: "unix", socket: "/run/mcp.sock", token: "fixture-capability" },
        nodes: [{ id: "one", description: "First task node" }, { id: "two", description: "Second task node" }],
    };
    writeFileSync(file, JSON.stringify(config));
    assert.deepEqual(readTaskNodes({ AGBENCH_MCP_NODES_FILE: file }), nodes);
    assert.throws(() => readTaskNodes({}), /AGBENCH_MCP_NODES_FILE/);
    writeFileSync(file, JSON.stringify({ ...config, nodes: [config.nodes[0], config.nodes[0]] }));
    assert.throws(() => readTaskNodes({ AGBENCH_MCP_NODES_FILE: file }), /Duplicate/);
});


test("report string limits remain enforced at execution despite grammar-friendly tool declarations", () => {
    for (const [field, limit] of [["summary", 4000], ["unresolved", 2000]] as const) {
        const value = (length: number) => ({ ...report(), [field]: field === "summary" ? "x".repeat(length) : ["x".repeat(length)] });
        assert.doesNotThrow(() => validateStageReport(value(limit), nodes));
        assert.throws(() => validateStageReport(value(limit + 1), nodes));
    }
    const knownNodes = new Set(["n".repeat(128), "n".repeat(129)]);
    for (const validate of [validateAssignment, validateStageReport]) {
        const value = (node: string, path: string) => validate === validateAssignment
            ? { ...assignment(), input_refs: [{ node, path }] }
            : { ...report(), artifacts: [{ node, path }] };
        assert.doesNotThrow(() => validate(value("n".repeat(128), "/" + "a".repeat(4095)), knownNodes));
        assert.throws(() => validate(value("n".repeat(129), reference.path), knownNodes));
        assert.throws(() => validate(value("n".repeat(128), "/" + "a".repeat(4096)), knownNodes));
    }
});
