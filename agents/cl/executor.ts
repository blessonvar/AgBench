import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readTaskNodes, STAGE_REPORT_TYPE, StageReportParameters, validateStageReport, type StageReport } from "./contract.ts";

const ENVIRONMENT_TOOLS = ["read", "bash", "edit", "write", "grep", "find", "ls"];

/** Register permissions and stage handoff for the persistent Local Executor.
 * @param pi Extension API of the current Local Pi session.
 * @param nodeIds Public node IDs for this task; read from the runtime MCP configuration by default.
 * @returns No return value; report_stage hands control to the controller through tool result details.
 * @throws Prevents loading for invalid MCP configuration or missing environment tools; invalid reports retain control of the current stage.
 * @remarks report_stage must be the only tool in its batch so native terminate preserves the complete tool result
 * and ends the current loop; mixed batches are rejected before any tool executes.
 */
export default function registerLocalExecutor(pi: ExtensionAPI, nodeIds: ReadonlySet<string> = readTaskNodes()): void {
    let report: StageReport | undefined;
    let mixedReportBatch = false;
    pi.registerTool({
        name: "report_stage",
        label: "Report stage",
        description: "Submit stage results and return control to Cloud. Write detailed artifacts and evidence directly to the task filesystem and submit only node/path references. Do not perform further operations after this tool.",
        parameters: StageReportParameters,
        executionMode: "sequential",
        async execute(_toolCallId, params) {
            if (mixedReportBatch) throw new Error("Call report_stage alone after completing environment tool calls.");
            if (report) throw new Error("This stage has already handed control back to Cloud.");
            report = validateStageReport(params, nodeIds);
            return {
                content: [{ type: "text", text: JSON.stringify(report) }],
                details: { type: STAGE_REPORT_TYPE, schema_version: 1, report },
                terminate: true,
            };
        },
    });
    pi.on("session_start", () => {
        const available = new Set(pi.getAllTools().map((tool) => tool.name));
        const missing = ENVIRONMENT_TOOLS.filter((tool) => !available.has(tool));
        if (missing.length) throw new Error(`CL Local Executor is missing environment tools: ${missing.join(", ")}`);
        pi.setActiveTools([...ENVIRONMENT_TOOLS, "report_stage"]);
    });
    pi.on("before_agent_start", () => { report = undefined; mixedReportBatch = false; });
    pi.on("message_end", (event) => {
        if (event.message.role !== "assistant") return;
        const calls = event.message.content.filter((item) => item.type === "toolCall");
        mixedReportBatch = calls.length > 1 && calls.some((item) => item.name === "report_stage");
    });
    pi.on("tool_call", (event) => {
        if (report) return { block: true, terminate: true, reason: "Stage reported; await the next Cloud assignment." };
        if (mixedReportBatch) return { block: true, reason: "A batch containing report_stage must contain exactly one tool call. Complete environment operations first, then call report_stage alone." };
        if (![...ENVIRONMENT_TOOLS, "report_stage"].includes(event.toolName)) {
            return { block: true, reason: "CL Local Executor only has environment tools and report_stage; recursive delegation is unavailable." };
        }
    });
}
