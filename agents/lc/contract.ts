import { Type, type Static } from "typebox";
import { Check } from "typebox/value";
import { posix } from "node:path";
import { loadMcpRuntimeConfig } from "../../runtime/pi/mcp-adapter/src/node-config.ts";

const Text = () => Type.String({ minLength: 1, pattern: "\\S" });
const Reference = Type.Object({ node: Text(), path: Text() }, { additionalProperties: false });
const References = Type.Array(Reference);
const Notes = Type.Array(Text());
const FileName = Type.String({ pattern: "^[A-Za-z0-9][A-Za-z0-9._-]*$", minLength: 1 });
const FileContent = Type.String();
const Status = Type.Union(["proposal_ready", "needs_evidence", "blocked"].map(value => Type.Literal(value)));
const ReportFields = { status: Status, summary: Text(), evidence: References, next_actions: Notes, unresolved: Notes };

/** Local assessment of an actual execution-time check; not the private Verifier outcome. */
export const ReportCheckParameters = Type.Object({
    status: Type.Union([Type.Literal("passed"), Type.Literal("failed")]),
    summary: Text(), input_refs: Type.Optional(References),
}, { additionalProperties: false });

/** Focused Local help request; follow_up refers only to the currently retained Cloud issue. */
export const ConsultCloudParameters = Type.Object({
    question: Text(),
    context: Type.Optional(Type.String()),
    input_refs: Type.Optional(References),
    follow_up: Type.Optional(Type.Object({
        issue_id: Text(), previous_consultation: Text(),
    }, { additionalProperties: false })),
}, { additionalProperties: false });

/** Cloud handoff input; file bodies go to task-node storage rather than the Local conversation. */
export const HelpSubmissionParameters = Type.Object({
    ...ReportFields,
    artifacts: Type.Array(Type.Object({ node: Text(), name: FileName, content: FileContent }, { additionalProperties: false })),
}, { additionalProperties: false });

const HelpReportParameters = Type.Object({
    ...ReportFields,
    artifacts: Type.Array(Type.Object({
        node: Text(), path: Text(), name: FileName,
        bytes: Type.Integer({ minimum: 0 }),
        sha256: Type.String({ pattern: "^[a-f0-9]{64}$" }),
    }, { additionalProperties: false })),
}, { additionalProperties: false });

/** Focused reasoning request, with optional context, file references, and follow-up identity. */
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
    return result;
}

/** Validate request fields and task references before admitting a consultation.
 * @param value Untrusted consult_cloud arguments.
 * @param nodes Public task node identities.
 * @returns A normalized request, without reading files or establishing semantic progress.
 * @throws Error for invalid fields or references.
 */
export function validateConsultation(value: unknown, nodes: ReadonlySet<string>): Consultation {
    if (!Check(ConsultCloudParameters, value)) throw new Error("Invalid consult_cloud request.");
    const request = { ...value, context: value.context ?? "", input_refs: (value.input_refs ?? []).map(ref => validateReference(ref, nodes)) };
    return request;
}

/** Validate a Local check report and its public file references.
 * @param value Reported check status and actual observations.
 * @param nodes Public task node identities.
 * @returns Normalized report; its semantic truth remains Local-reported.
 * @throws Error for invalid fields or private/unknown references.
 */
export function validateCheckReport(value: unknown, nodes: ReadonlySet<string>) {
    if (!Check(ReportCheckParameters, value)) throw new Error("Invalid report_check request.");
    return { ...value, input_refs: (value.input_refs ?? []).map(ref => validateReference(ref, nodes)) };
}

/** Validate Cloud output before publishing any files.
 * @param value Untrusted submit_help arguments.
 * @param nodes Public task node identities.
 * @returns Validated submission, preserving candidate file content exactly.
 * @throws Error for invalid fields, nodes, or duplicate filenames.
 */
export function validateHelpSubmission(value: unknown, nodes: ReadonlySet<string>): HelpSubmission {
    if (!Check(HelpSubmissionParameters, value)) throw new Error("Invalid submit_help report.");
    const report = validateReportBase(value, nodes);
    const names = new Set<string>();
    for (const file of report.artifacts) {
        if (!nodes.has(file.node)) throw new Error(`Unknown task node: ${file.node}`);
        const key = `${file.node}/${file.name}`;
        if (names.has(key)) throw new Error("Duplicate artifact name on one node.");
        names.add(key);
    }
    return report;
}

/** Validate published receipts and the compact Local-facing report.
 * @param value Untrusted handoff report.
 * @param nodes Public task node identities.
 * @returns Normalized report; receipt syntax does not prove task correctness.
 * @throws Error for invalid fields, paths, or duplicate receipts.
 */
export function validateHelpReport(value: unknown, nodes: ReadonlySet<string>): HelpReport {
    if (!Check(HelpReportParameters, value)) throw new Error("Invalid published help report.");
    const report = validateReportBase(value, nodes);
    report.artifacts = report.artifacts.map(ref => validateReference(ref, nodes));
    const paths = report.artifacts.map(ref => `${ref.node}/${ref.path}`);
    if (new Set(paths).size !== paths.length) throw new Error("Duplicate artifact receipt.");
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
