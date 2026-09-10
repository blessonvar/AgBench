import { Type, type Static } from "typebox";
import { Check } from "typebox/value";
import { posix } from "node:path";
import { loadMcpRuntimeConfig } from "../../mcp/pi-extension/src/node-config.ts";

const Text = (maximum: number) => Type.String({ minLength: 1, maxLength: maximum, pattern: "\\S" });
const Reference = Type.Object({ node: Text(128), path: Text(4096) }, { additionalProperties: false });
const References = Type.Array(Reference, { maxItems: 32 });
const Notes = Type.Array(Text(2000), { maxItems: 16 });
const FileName = Type.String({ pattern: "^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$", minLength: 1, maxLength: 128 });
const FileContent = Type.String({ maxLength: 1048576 });
const Status = Type.Union(["proposal_ready", "needs_evidence", "blocked"].map(value => Type.Literal(value)));
const ReportFields = { status: Status, summary: Text(4000), evidence: References, next_actions: Notes, unresolved: Notes };

/** Focused Local help request; follow_up refers only to the currently retained Cloud issue. */
export const ConsultCloudParameters = Type.Object({
    reason: Type.Union(["difficult_problem", "repeated_failure", "conflicting_evidence", "no_progress", "unresolved_decision"].map(value => Type.Literal(value))),
    goal: Text(4000), input_refs: References,
    observations: Notes,
    constraints: Type.String({ maxLength: 4000 }), output_contract: Text(4000),
    follow_up: Type.Optional(Type.Object({
        issue_id: Text(128), previous_consultation: Text(128),
        actions_taken: Type.Array(Text(2000), { minItems: 1, maxItems: 16 }),
        new_evidence: Type.Array(Text(2000), { minItems: 1, maxItems: 16 }),
    }, { additionalProperties: false })),
}, { additionalProperties: false });

/** Cloud handoff input; file bodies go to task-node storage rather than the Local conversation. */
export const HelpSubmissionParameters = Type.Object({
    ...ReportFields,
    artifacts: Type.Array(Type.Object({ node: Text(128), name: FileName, content: FileContent }, { additionalProperties: false }), { maxItems: 16 }),
}, { additionalProperties: false });

const HelpReportParameters = Type.Object({
    ...ReportFields,
    artifacts: Type.Array(Type.Object({
        node: Text(128), path: Text(4096), name: FileName,
        bytes: Type.Integer({ minimum: 0, maximum: 1048576 }),
        sha256: Type.String({ pattern: "^[a-f0-9]{64}$" }),
    }, { additionalProperties: false }), { maxItems: 16 }),
}, { additionalProperties: false });

/** Validated focused help request, with an optional evidence-bearing follow-up. */
export type Consultation = Static<typeof ConsultCloudParameters>;
/** Unpublished candidate files and the Cloud's declared outcome. */
export type HelpSubmission = Static<typeof HelpSubmissionParameters>;
/** Published file receipts and a compact report; proposal_ready does not imply verification. */
export type HelpReport = Static<typeof HelpReportParameters>;
/** Marker accepted only from successful submit_help execution events. */
export const HELP_REPORT_TYPE = "agbench.lc.help_report";

function validateReference<T extends { node: string; path: string }>(ref: T, nodes: ReadonlySet<string>): T {
    if (!nodes.has(ref.node)) throw new Error(`Unknown task node: ${ref.node}`);
    if (!posix.isAbsolute(ref.path) || ref.path.includes("\\") || /[\u0000-\u001f\u007f]/.test(ref.path) || ref.path.split("/").includes("..")) {
        throw new Error("Reference path must be an absolute POSIX path without parent traversal.");
    }
    const path = posix.normalize(ref.path);
    if (["/tests", "/logs/verifier"].some(root => path === root || path.startsWith(`${root}/`))) {
        throw new Error("References cannot target private Verifier paths.");
    }
    return { ...ref, path };
}

function validateReportBase<T extends HelpSubmission | HelpReport>(report: T, nodes: ReadonlySet<string>): T {
    const result = { ...report, evidence: report.evidence.map(ref => validateReference(ref, nodes)) };
    if (JSON.stringify({ ...result, artifacts: [] }).length > 16000) throw new Error("Help summary exceeds 16000 characters; store detailed results in artifacts.");
    return result;
}

/** Validate request fields and task references before admitting a consultation.
 * @param value Untrusted consult_cloud arguments.
 * @param nodes Public task node identities.
 * @returns A normalized request, without reading files or establishing semantic progress.
 * @throws Error for invalid fields, references, or an oversized assignment.
 */
export function validateConsultation(value: unknown, nodes: ReadonlySet<string>): Consultation {
    if (!Check(ConsultCloudParameters, value)) throw new Error("Invalid consult_cloud request.");
    const request = { ...value, input_refs: value.input_refs.map(ref => validateReference(ref, nodes)) };
    if (JSON.stringify(request).length > 24000) throw new Error("Consultation exceeds 24000 characters; use focused evidence and file references.");
    return request;
}

/** Validate Cloud output before publishing any files.
 * @param value Untrusted submit_help arguments.
 * @param nodes Public task node identities.
 * @returns Validated submission, preserving candidate file content exactly.
 * @throws Error for invalid fields, nodes, duplicate filenames, or UTF-8 byte limits.
 */
export function validateHelpSubmission(value: unknown, nodes: ReadonlySet<string>): HelpSubmission {
    if (!Check(HelpSubmissionParameters, value)) throw new Error("Invalid submit_help report.");
    const report = validateReportBase(value, nodes);
    let bytes = 0;
    const names = new Set<string>();
    for (const file of report.artifacts) {
        if (!nodes.has(file.node)) throw new Error(`Unknown task node: ${file.node}`);
        const key = `${file.node}/${file.name}`;
        if (names.has(key)) throw new Error("Duplicate artifact name on one node.");
        names.add(key);
        const size = Buffer.byteLength(file.content, "utf8");
        if (size > 1048576) throw new Error("Artifact exceeds 1 MiB of UTF-8 content.");
        bytes += size;
    }
    if (bytes > 4194304) throw new Error("Help artifacts exceed 4 MiB of UTF-8 content.");
    return report;
}

/** Validate published receipts and the compact Local-facing report.
 * @param value Untrusted handoff report.
 * @param nodes Public task node identities.
 * @returns Normalized report; receipt syntax does not prove task correctness.
 * @throws Error for invalid fields, paths, duplicate receipts, or oversized reports.
 */
export function validateHelpReport(value: unknown, nodes: ReadonlySet<string>): HelpReport {
    if (!Check(HelpReportParameters, value)) throw new Error("Invalid published help report.");
    const report = validateReportBase(value, nodes);
    report.artifacts = report.artifacts.map(ref => validateReference(ref, nodes));
    const paths = report.artifacts.map(ref => `${ref.node}/${ref.path}`);
    if (new Set(paths).size !== paths.length) throw new Error("Duplicate artifact receipt.");
    if (JSON.stringify(report).length > 16000) throw new Error("Help report exceeds 16000 characters; shorten the handoff.");
    return report;
}

/** Extract the sole trusted handoff channel from raw Pi events.
 * @param event Raw child event; ordinary assistant text is never a handoff.
 * @param nodes Public task node identities.
 * @returns Validated report, or undefined for unrelated/failed tool events.
 * @throws Error if a successful submit_help event has an invalid marker or report.
 */
export function helpReportFromEvent(event: Record<string, any>, nodes: ReadonlySet<string>): HelpReport | undefined {
    if (event.type !== "tool_execution_end" || event.toolName !== "submit_help" || event.isError !== false) return undefined;
    const details = event.result?.details;
    if (details?.type !== HELP_REPORT_TYPE || details.schema_version !== 1) throw new Error("Invalid submit_help transport marker.");
    return validateHelpReport(details.report, nodes);
}

/** Read node identities without exposing gateway credentials in model context.
 * @param env Runtime environment containing AGBENCH_MCP_NODES_FILE.
 * @returns Validated public task node IDs.
 * @throws Error for missing or invalid MCP configuration.
 */
export function readTaskNodes(env: NodeJS.ProcessEnv = process.env): ReadonlySet<string> {
    if (!env.AGBENCH_MCP_NODES_FILE) throw new Error("AGBENCH_MCP_NODES_FILE is not set");
    return new Set(loadMcpRuntimeConfig(env.AGBENCH_MCP_NODES_FILE).nodes.map(node => node.id));
}
