import assert from "node:assert/strict";
import test from "node:test";
import { validateConsultation, validateCheckReport, validateHelpSubmission, validateHelpReport, helpReportFromEvent, HELP_REPORT_TYPE } from "../../../../../agents/lc/contract.ts";

const nodes = new Set(["workspace", "data"]);
const request = { question: "Which algorithm fits this problem?", context: "", input_refs: [] };
const submission = { status: "proposal_ready", summary: "Candidate ready", artifacts: [{ node: "workspace", name: "fix.patch", content: "original bytes\n" }], evidence: [], next_actions: [], unresolved: [] };

test("question-only consultations normalize optional fields without inventing evidence", () => {
    assert.deepEqual(validateConsultation({ question: request.question }, nodes), request);
    assert.deepEqual(validateConsultation({ ...request, context: "Preserve the public API" }, nodes),
        { ...request, context: "Preserve the public API" });
    for (const value of [{}, { question: "" }, { question: " \n " }, { question: 1 },
        { ...request, context: [] }, { ...request, input_refs: null }, { ...request, reason: "difficult_problem" }]) {
        assert.throws(() => validateConsultation(value, nodes));
    }
});

test("clarification follow-ups need only current reference IDs and have no text-size quotas", () => {
    const follow_up = { issue_id: "issue-1", previous_consultation: "consultation-1" };
    assert.deepEqual(validateConsultation({ question: "Why is that algorithm suitable?", follow_up }, nodes),
        { question: "Why is that algorithm suitable?", context: "", input_refs: [], follow_up });
    for (const value of [{ issue_id: "issue-1" }, { ...follow_up, previous_consultation: " " },
        { ...follow_up, actions_taken: [] }, { ...follow_up, new_evidence: [] }]) {
        assert.throws(() => validateConsultation({ ...request, follow_up: value }, nodes));
    }
    assert.doesNotThrow(() => validateConsultation({ question: "a".repeat(4001), context: "a".repeat(40001) }, nodes));
});

test("consultation references still reject unknown nodes and private or malformed paths", () => {
    assert.deepEqual(validateConsultation({ ...request, input_refs: [{ node: "data", path: "/app//input.csv" }] }, nodes).input_refs,
        [{ node: "data", path: "/app/input.csv" }]);
    for (const path of ["relative", "/app/../tests/a", "/tests", "/tests/a", "/logs/verifier", "/logs/verifier/a", "/app/a\u0000"]) {
        assert.throws(() => validateConsultation({ ...request, input_refs: [{ node: "workspace", path }] }, nodes));
    }
    assert.throws(() => validateConsultation({ ...request, input_refs: [{ node: "missing", path: "/app/a" }] }, nodes));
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


test("execution-time check reports validate outcomes and preserve public evidence references", () => {
    const passed = { status: "passed", summary: "Observed values satisfy the expected bound" };
    assert.deepEqual(validateCheckReport(passed, nodes), { ...passed, input_refs: [] });
    const failed = { status: "failed", summary: "Expected two records, observed three", input_refs: [{ node: "data", path: "/app//output.json" }] };
    assert.deepEqual(validateCheckReport(failed, nodes), { ...failed, input_refs: [{ node: "data", path: "/app/output.json" }] });
    for (const value of [{}, { ...passed, status: "verified" }, { ...passed, summary: " " }, { ...passed, input_refs: null },
        { ...passed, reward: 1 }, { ...failed, input_refs: [{ node: "missing", path: "/app/output" }] }]) {
        assert.throws(() => validateCheckReport(value, nodes));
    }
    for (const path of ["relative", "/app/../tests/a", "/tests/a", "/logs/verifier/reward.txt"]) {
        assert.throws(() => validateCheckReport({ ...failed, input_refs: [{ node: "data", path }] }, nodes));
    }
});
