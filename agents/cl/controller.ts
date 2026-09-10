import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { registerOrganizationBudget } from "../../runtime/pi/extensions/organization-budget.ts";
import type { PersistentChild } from "../../runtime/pi/persistent-child.ts";
import { ExecuteLocalParameters, readTaskNodes, stageReportFromEvent, validateAssignment, type StageReport } from "./contract.ts";

/** Fixed Cloud tool boundary for read-only inspection and stage scheduling. */
export const CLOUD_TOOLS = ["read", "ls", "find", "grep", "execute_local"] as const;

/** Register stage scheduling for the Cloud Planner and one persistent Local Executor.
 * @param pi Cloud Pi API; exposes only read-only environment tools and execute_local.
 * @param executor Persistent child exclusive to this attempt, preserving its session between stages.
 * @param parentPrompt Cloud system prompt addition owned by this architecture.
 * @param env Shared deadline and opt-in token configuration, plus the MCP node file for this attempt.
 * @returns No return value; registers tools, permissions, and final session cleanup hooks.
 * @throws Prevents loading for invalid budget configuration; invalid stages or execution failures return tool errors.
 * @remarks File references validate only location and structure; they do not replace actual checks or the private Verifier.
 */
export function registerCloudLocal(
    pi: ExtensionAPI, executor: PersistentChild, parentPrompt: string,
    env: NodeJS.ProcessEnv = process.env,
): void {
    const budget = registerOrganizationBudget(pi, "cloud-planner-local-executor", parentPrompt, env);
    let busy = false;
    let stages = 0;
    const snapshot = () => ({ ...budget.snapshot(), stages, concurrency: 1 });
    pi.on("session_start", () => pi.setActiveTools([...CLOUD_TOOLS]));
    pi.on("tool_call", (event) => {
        const reason = budget.snapshot().stopReason;
        if (reason) return { block: true, terminate: true, reason };
        if (!(CLOUD_TOOLS as readonly string[]).includes(event.toolName)) {
            return { block: true, reason: "Cloud may inspect task files; delegate execution and changes through execute_local." };
        }
        if (busy) return { block: true, reason: "Wait for the active local stage before inspecting or scheduling more work." };
    });
    // Pi receives one Cloud prompt per attempt; stage handoffs do not settle the Cloud agent.
    pi.on("agent_settled", async () => { await executor.close(); });
    pi.on("session_shutdown", async () => { await executor.close(); });

    pi.registerTool({
        name: "execute_local", label: "Local executor", executionMode: "sequential",
        description: "Continue one persistent local executor with a complete execution stage. " +
            "Provide a concrete goal, task node/file references, concise new instructions, and scope/acceptance criteria. " +
            "The executor keeps its prior context, writes artifacts and detailed evidence directly to task files, " +
            "then returns a compact report_stage handoff. Only one local stage may run at a time. " +
            "Read returned files to inspect actual results; completed means this stage, not benchmark verification.",
        parameters: ExecuteLocalParameters,
        async execute(toolCallId, params, signal, _onUpdate, ctx) {
            const failure = (reason: string, stageId?: string, report?: StageReport) => ({
                content: [{ type: "text" as const, text: JSON.stringify({
                    ...(stageId ? { stage_id: stageId } : {}), error: reason,
                    ...(report ? { partial_report: report } : {}),
                }) }],
                isError: true, details: { organization: snapshot(), stage_id: stageId, report },
            });
            const reason = budget.snapshot().stopReason;
            if (reason) return failure(reason);
            if (signal?.aborted) return failure("Local stage canceled before admission.");
            if (busy) return failure("Another local stage is active.");
            let nodes: ReadonlySet<string>;
            let assignment;
            try {
                nodes = readTaskNodes(env);
                assignment = validateAssignment(params, nodes);
            } catch (error) { return failure(String(error)); }
            busy = true;
            const stageId = `stage-${++stages}`;
            const stageSignal = signal ? AbortSignal.any([signal, budget.signal]) : budget.signal;
            let report: StageReport | undefined;
            let protocolError: string | undefined;
            try {
                const outcome = await executor.run({
                    toolCallId, ordinal: 1, role: "executor", toolAccess: "workload",
                    task: JSON.stringify({ stage_id: stageId, ...assignment }), signal: stageSignal,
                    onUsage: (usage, provider) => budget.account(usage, provider, ctx),
                    metadata: { phase: "execution", stage_id: stageId },
                    onEvent(event) {
                        try {
                            const candidate = stageReportFromEvent(event, nodes);
                            if (!candidate) return;
                            if (report) throw new Error("More than one report_stage handoff in one stage.");
                            report = candidate;
                        } catch (error) { protocolError = String(error); }
                    },
                }, ctx);
                if (stageSignal.aborted) throw new Error("Local stage canceled.");
                if (protocolError) throw new Error(protocolError);
                if (outcome.failed) throw new Error(outcome.text || "Local executor failed.");
                if (!report) throw new Error("Local executor stopped without report_stage. Continue the same executor to request a structured handoff; do not treat assistant prose as completion.");
                return {
                    content: [{ type: "text" as const, text: JSON.stringify({ stage_id: stageId, ...report }) }],
                    isError: false,
                    details: { organization: snapshot(), stage_id: stageId, report, executor: outcome.details },
                };
            } catch (error) { return failure(String(error), stageId, report); }
            finally { busy = false; }
        },
    });
}
