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

test("protocol rejects old Worker fields,missing fields,whitespace goals", () => {
    for (const value of [
        { ...assignment(), write: true }, { ...assignment(), dependencies: [] },
        { goal: "Goal only" }, { ...assignment(), goal: "   " },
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

test("reports require exact compact structure without coercion", () => {
    for (const value of [
        { ...report(), status: "success" }, { ...report(), status: { toString: () => "completed" } },
        { ...report(), result: "Legacy protocol" }, { ...report(), summary: " " },
        { ...report(), unresolved: "Issue" }, { ...report(), unresolved: [" "] },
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


test("message size guidance does not reject long assignments or stage handoffs", () => {
    const input = { ...assignment(), goal: "x".repeat(4001), instructions: "x".repeat(24001), input_refs: Array(33).fill(reference) };
    assert.deepEqual(validateAssignment(input, nodes), input);
    const output = { ...report(), summary: "x".repeat(16001), evidence: Array(33).fill(reference), unresolved: Array(17).fill("x".repeat(2001)) };
    assert.deepEqual(validateStageReport(output, nodes), output);
    assert.deepEqual(stageReportFromEvent(event({ type: STAGE_REPORT_TYPE, schema_version: 1, report: output }), nodes), output);
});
