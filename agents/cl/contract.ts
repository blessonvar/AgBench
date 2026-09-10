import { Type, type Static } from "typebox";
import { posix } from "node:path";
import { loadMcpRuntimeConfig } from "../../mcp/pi-extension/src/node-config.ts";

// Keep string caps in validators and descriptions: bounded strings expand llama.cpp tool grammars excessively.
const ArtifactReference = Type.Object({
    node: Type.String({ minLength: 1, description: "Node ID in the current task environment, at most 128 characters." }),
    path: Type.String({ minLength: 1, description: "Absolute POSIX path to a file or directory inside the referenced node, at most 4096 characters." }),
}, { additionalProperties: false });

/** Complete execution stage assigned by Cloud; file contents are read from references as needed. */
export const ExecuteLocalParameters = Type.Object({
    goal: Type.String({ minLength: 1, maxLength: 4000, description: "Concrete goal to accomplish in this stage." }),
    input_refs: Type.Array(ArtifactReference, { maxItems: 32, description: "Node/path references to input files; use an empty array when there are none." }),
    instructions: Type.String({ maxLength: 16000, description: "Necessary incremental context and execution constraints; do not copy the full history or file contents." }),
    output_contract: Type.String({ minLength: 1, maxLength: 4000, description: "Stage acceptance criteria, permitted modification scope, and delivery paths." }),
}, { additionalProperties: false });

/** Compact report explicitly returning control from Local; completed refers only to the current stage. */
export const StageReportParameters = Type.Object({
    status: Type.Union([Type.Literal("completed"), Type.Literal("blocked"), Type.Literal("needs_decision")]),
    summary: Type.String({ minLength: 1, description: "Brief results and check conclusions, at most 4000 characters; do not copy full output or logs." }),
    artifacts: Type.Array(ArtifactReference, { maxItems: 32, description: "References to deliverables written directly to the task filesystem." }),
    evidence: Type.Array(ArtifactReference, { maxItems: 32, description: "References to files containing detailed check results or execution records." }),
    unresolved: Type.Array(Type.String({ minLength: 1, description: "Unresolved item, at most 2000 characters." }), { maxItems: 16 }),
}, { additionalProperties: false });

/** File reference within a task node; does not imply that the file exists or its contents have been verified. */
export type ArtifactRef = Static<typeof ArtifactReference>;
/** Stage assignment from Cloud to the persistent Local session. */
export type Assignment = Static<typeof ExecuteLocalParameters>;
/** Local stage status, artifact references, and unresolved items. */
export type StageReport = Static<typeof StageReportParameters>;
/** Transport marker used exclusively by report_stage tool results. */
export const STAGE_REPORT_TYPE = "agbench.cl.stage_report";

function record(value: unknown, fields: readonly string[], label: string): Record<string, unknown> {
    if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error(`Invalid ${label}: expected object.`);
    const result = value as Record<string, unknown>;
    if (Object.keys(result).length !== fields.length || fields.some((field) => !Object.hasOwn(result, field))
        || Object.keys(result).some((field) => !fields.includes(field))) throw new Error(`Invalid ${label}: unexpected or missing fields.`);
    return result;
}

function text(value: unknown, label: string, maximum: number, allowEmpty = false): string {
    if (typeof value !== "string" || value.length > maximum || (!allowEmpty && !value.trim())) throw new Error(`Invalid ${label}.`);
    return value;
}

function refs(value: unknown, nodeIds: ReadonlySet<string>, label: string): ArtifactRef[] {
    if (!Array.isArray(value) || value.length > 32) throw new Error(`Invalid ${label}: expected at most 32 references.`);
    return value.map((item, index) => {
        const ref = record(item, ["node", "path"], `${label}[${index}]`);
        const node = text(ref.node, "reference node", 128);
        const path = text(ref.path, "reference path", 4096);
        if (!nodeIds.has(node)) throw new Error(`Unknown task node: ${node}`);
        if (!posix.isAbsolute(path) || path.includes("\\") || /[\u0000-\u001f\u007f]/.test(path)
            || path.split("/").includes("..")) throw new Error("Reference path must be an absolute POSIX path without parent traversal.");
        const normalized = posix.normalize(path);
        if (["/tests", "/logs/verifier"].some((root) => normalized === root || normalized.startsWith(`${root}/`))) {
            throw new Error("References cannot target private Verifier paths.");
        }
        return { node, path: normalized };
    });
}

/** Validate a complete stage assignment and normalize file references.
 * @param value Unvalidated tool arguments.
 * @param nodeIds Public node IDs for this task.
 * @returns Validated assignment; does not access the filesystem or verify semantic acceptance criteria.
 * @throws Throws Error for invalid fields, nodes, or paths.
 */
export function validateAssignment(value: unknown, nodeIds: ReadonlySet<string>): Assignment {
    const item = record(value, ["goal", "input_refs", "instructions", "output_contract"], "execute_local assignment");
    return {
        goal: text(item.goal, "goal", 4000),
        input_refs: refs(item.input_refs, nodeIds, "input_refs"),
        instructions: text(item.instructions, "instructions", 16000, true),
        output_contract: text(item.output_contract, "output_contract", 4000),
    };
}

/** Validate a compact stage report without treating completed as proof of task correctness.
 * @param value Unvalidated report_stage arguments or transport report.
 * @param nodeIds Public node IDs for this task.
 * @returns Validated report; artifacts/evidence may be empty, and Cloud checks their contents as needed.
 * @throws Throws Error for invalid fields, lengths, nodes, or paths.
 */
export function validateStageReport(value: unknown, nodeIds: ReadonlySet<string>): StageReport {
    const item = record(value, ["status", "summary", "artifacts", "evidence", "unresolved"], "stage report");
    if (typeof item.status !== "string" || !["completed", "blocked", "needs_decision"].includes(item.status)) throw new Error("Invalid stage report status.");
    if (!Array.isArray(item.unresolved) || item.unresolved.length > 16) throw new Error("Invalid unresolved: expected at most 16 items.");
    const report: StageReport = {
        status: item.status as StageReport["status"],
        summary: text(item.summary, "summary", 4000),
        artifacts: refs(item.artifacts, nodeIds, "artifacts"),
        evidence: refs(item.evidence, nodeIds, "evidence"),
        unresolved: item.unresolved.map((entry) => text(entry, "unresolved item", 2000)),
    };
    if (JSON.stringify(report).length > 16000) throw new Error("Stage report exceeds 16000 characters; keep detailed evidence in files.");
    return report;
}

/** Extract a report from a successful report_stage execution event, ignoring assistant text and other tools.
 * @param event Raw Pi event forwarded by the persistent transport.
 * @param nodeIds Public node IDs for this task.
 * @returns Validated stage report, or undefined for events that are not reports.
 * @throws Throws Error when a successful report_stage event has an invalid marker or report.
 */
export function stageReportFromEvent(event: unknown, nodeIds: ReadonlySet<string>): StageReport | undefined {
    if (!event || typeof event !== "object") return undefined;
    const item = event as Record<string, unknown>;
    if (item.type !== "tool_execution_end" || item.toolName !== "report_stage" || item.isError !== false) return undefined;
    const result = item.result as Record<string, unknown> | undefined;
    const details = result?.details as Record<string, unknown> | undefined;
    if (!details || details.type !== STAGE_REPORT_TYPE || details.schema_version !== 1) throw new Error("Invalid report_stage transport marker.");
    return validateStageReport(details.report, nodeIds);
}

/** Read public task node IDs for this attempt without exposing the gateway capability to the model.
 * @param env Process environment supplied by the runtime.
 * @returns Validated node IDs.
 * @throws Throws Error when the MCP configuration is missing or invalid.
 */
export function readTaskNodes(env: NodeJS.ProcessEnv = process.env): ReadonlySet<string> {
    if (!env.AGBENCH_MCP_NODES_FILE) throw new Error("AGBENCH_MCP_NODES_FILE is not set");
    return new Set(loadMcpRuntimeConfig(env.AGBENCH_MCP_NODES_FILE).nodes.map((node) => node.id));
}
