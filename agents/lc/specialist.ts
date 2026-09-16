import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { publishHelpArtifacts } from "./artifacts.ts";
import {
    HELP_REPORT_TYPE, HelpSubmissionParameters, readTaskNodes, validateHelpReport,
    validateHelpSubmission, type HelpReport,
} from "./contract.ts";

const READ_TOOLS = ["read", "ls", "find", "grep"];
const ALLOWED_TOOLS = [...READ_TOOLS, "submit_help"];

/** Register the Cloud Specialist's read permissions and explicit artifact handoff.
 * @param pi Extension API for the current Cloud session.
 * @param nodeIds Public task node IDs; loaded from the runtime configuration by default.
 * @param publish Artifact publisher; writes through the task MCP gateway rather than the Agent filesystem.
 * @returns No return value; successful submit_help results carry a validated report and terminate the current loop.
 * @throws Fails loading for missing read tools or invalid configuration; submission errors retain control for correction.
 * @remarks A handoff must be a standalone tool call. Hidden tools are also blocked before execution.
 */
export default function registerCloudSpecialist(
    pi: ExtensionAPI,
    nodeIds: ReadonlySet<string> = readTaskNodes(),
    publish: typeof publishHelpArtifacts = publishHelpArtifacts,
): void {
    let report: HelpReport | undefined;
    let mixedSubmissionBatch = false;
    let publishing = false;
    pi.registerTool({
        name: "submit_help",
        label: "Submit help",
        description: "Return a focused proposal, a request for evidence, or a blocker to Local. Submit candidate file contents here; the runtime publishes them and returns task-node references. Proposal files are not applied or verified automatically. Call this tool alone after completing reads.",
        parameters: HelpSubmissionParameters,
        executionMode: "sequential",
        async execute(_toolCallId, params, signal) {
            if (mixedSubmissionBatch) throw new Error("Call submit_help alone after completing read tools.");
            if (report) throw new Error("This consultation has already handed control back to Local.");
            if (publishing) throw new Error("A help submission is already being published.");
            signal?.throwIfAborted();
            const submission = validateHelpSubmission(params, nodeIds);
            publishing = true;
            try {
                const artifacts = await publish(submission.artifacts, signal);
                signal?.throwIfAborted();
                const result = validateHelpReport({ ...submission, artifacts }, nodeIds);
                report = result;
                return {
                    content: [{ type: "text", text: JSON.stringify(result) }],
                    details: { type: HELP_REPORT_TYPE, schema_version: 1, report: result },
                    terminate: true,
                };
            } finally {
                publishing = false;
            }
        },
    });
    pi.on("session_start", () => {
        const available = new Set(pi.getAllTools().map((tool) => tool.name));
        const missing = READ_TOOLS.filter((tool) => !available.has(tool));
        if (missing.length) throw new Error(`LC Cloud Specialist is missing read tools: ${missing.join(", ")}`);
        pi.setActiveTools(ALLOWED_TOOLS);
    });
    pi.on("before_agent_start", () => {
        report = undefined; mixedSubmissionBatch = false;
    });
    pi.on("message_end", (event) => {
        if (event.message.role !== "assistant") return;
        const calls = event.message.content.filter((item) => item.type === "toolCall");
        mixedSubmissionBatch = calls.length > 1 && calls.some((item) => item.name === "submit_help");
    });
    pi.on("tool_call", (event) => {
        if (report) return { block: true, terminate: true, reason: "Help submitted; await the next Local consultation." };
        if (mixedSubmissionBatch) return { block: true, reason: "A batch containing submit_help must contain exactly one tool call. Complete reads first, then call submit_help alone." };
        if (publishing) return { block: true, reason: "Wait for the active help submission." };
        if (!ALLOWED_TOOLS.includes(event.toolName)) {
            return { block: true, reason: "LC Cloud Specialist may only read task files and submit_help; execution, direct writes, and recursive delegation are unavailable." };
        }
    });
}
