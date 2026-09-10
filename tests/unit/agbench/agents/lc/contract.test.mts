import assert from "node:assert/strict";
import test from "node:test";
import { validateConsultation, validateHelpSubmission, validateHelpReport, helpReportFromEvent, HELP_REPORT_TYPE } from "../../../../../agents/lc/contract.ts";

const nodes = new Set(["workspace", "data"]);
const request = { reason: "unresolved_decision", goal: "Choose an algorithm", input_refs: [], observations: [], constraints: "", output_contract: "Give a concrete candidate" };
const submission = { status: "proposal_ready", summary: "Candidate ready", artifacts: [{ node: "workspace", name: "fix.patch", content: "original bytes\n" }], evidence: [], next_actions: [], unresolved: [] };

test("requests allow early help but reject ambiguous nodes, private paths, malformed follow-ups", () => {
    assert.deepEqual(validateConsultation(request, nodes), request);
    for (const path of ["relative", "/app/../tests/a", "/tests/a", "/logs/verifier/a", "/app/a\u0000"]) {
        assert.throws(() => validateConsultation({ ...request, input_refs: [{ node: "workspace", path }] }, nodes));
    }
    assert.throws(() => validateConsultation({ ...request, input_refs: [{ node: "missing", path: "/app/a" }] }, nodes));
    assert.throws(() => validateConsultation({ ...request, follow_up: { issue_id: "issue-1" } }, nodes));
    assert.doesNotThrow(() => validateConsultation({ ...request, goal: "a".repeat(4001), observations: Array(17).fill("a".repeat(2001)) }, nodes));
});

test("candidate validation preserves bytes without artifact size quotas", () => {
    assert.deepEqual(validateHelpSubmission(submission, nodes), submission);
    for (const name of ["../fix", "/tmp/fix", ".hidden", "a/b", "a\\b", "bad name"]) {
        assert.throws(() => validateHelpSubmission({ ...submission, artifacts: [{ ...submission.artifacts[0], name }] }, nodes));
    }
    assert.throws(() => validateHelpSubmission({ ...submission, artifacts: Array(2).fill(submission.artifacts[0]) }, nodes), /Duplicate/);
    assert.doesNotThrow(() => validateHelpSubmission({ ...submission, artifacts: [{ ...submission.artifacts[0], content: "\u00e9".repeat(600000) }] }, nodes));
    assert.doesNotThrow(() => validateHelpSubmission({ ...submission, artifacts: Array.from({ length: 5 }, (_, i) => ({ node: "workspace", name: `part-${i}`, content: "a".repeat(1048576) })) }, nodes));
    assert.doesNotThrow(() => validateHelpSubmission({ ...submission, artifacts: [{ ...submission.artifacts[0], content: "" }] }, nodes));
});

test("reports require verified receipt shape and explicit successful submit_help transport marker", () => {
    const report = { ...submission, artifacts: [{ node: "workspace", path: "/tmp/agbench-help/fix.patch", name: "fix.patch", bytes: 15, sha256: "a".repeat(64) }] };
    assert.deepEqual(validateHelpReport(report, nodes), report);
    const event = { type: "tool_execution_end", toolName: "submit_help", isError: false, result: { details: { type: HELP_REPORT_TYPE, schema_version: 1, report } } };
    assert.deepEqual(helpReportFromEvent(event, nodes), report);
    assert.equal(helpReportFromEvent({ ...event, isError: true }, nodes), undefined);
    assert.equal(helpReportFromEvent({ type: "message_end", report }, nodes), undefined);
    assert.throws(() => helpReportFromEvent({ ...event, result: {} }, nodes), /marker/);
    assert.throws(() => validateHelpReport({ ...report, artifacts: Array(2).fill(report.artifacts[0]) }, nodes), /Duplicate/);
    assert.throws(() => validateHelpReport({ ...report, artifacts: [{ ...report.artifacts[0], sha256: "bad" }] }, nodes));
});

test("long handoff text and large artifact lists are preserved", () => {
    const value = { ...submission, summary: "a".repeat(16001), next_actions: Array(17).fill("a".repeat(2001)), evidence: Array(33).fill({ node: "workspace", path: "/app/input" }) };
    assert.deepEqual(validateHelpSubmission(value, nodes), value);
    const published = { ...value, artifacts: [] };
    assert.deepEqual(validateHelpReport(published, nodes), published);
    assert.doesNotThrow(() => validateHelpSubmission({ ...submission, artifacts: Array.from({ length: 17 }, (_, i) => ({ node: "workspace", name: `part-${i}`, content: "x" })) }, nodes));
});
