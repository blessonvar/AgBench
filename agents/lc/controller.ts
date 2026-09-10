import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import type { PersistentChild } from "../../runtime/pi/persistent-child.ts";
import { registerOrganizationBudget } from "../../runtime/pi/extensions/organization-budget.ts";
import { ConsultCloudParameters, helpReportFromEvent, readTaskNodes, validateConsultation, type HelpReport } from "./contract.ts";

/** Local retains execution authority; internal artifact publication is not a model tool. */
export const LOCAL_TOOLS = ["read", "bash", "edit", "write", "ls", "find", "grep", "consult_cloud"] as const;

interface Issue {
    id: string;
    session?: PersistentChild;
    closing?: Promise<void>;
    lastConsultation: string;
    evidence: Set<string>;
    failed: boolean;
}

/** Register on-demand Cloud help with one retained session per current issue.
 * @param pi Local Pi API; owns task execution, checks, and final delivery.
 * @param createSpecialist Factory for a lazy Cloud session with LC-owned permissions and prompts.
 * @param parentPrompt Local role instructions.
 * @param env Shared deadline/accounting configuration and MCP node document; no call-count limit exists.
 * @returns No return value; registers consult_cloud, role guards, and session cleanup.
 * @throws Invalid budget configuration prevents loading; invalid requests or failed consultations return tool errors.
 * @remarks Follow-up evidence is checked structurally, not semantically. Cloud handoff is a proposal, not task verification.
 */
export function registerLocalCloud(
    pi: ExtensionAPI, createSpecialist: () => PersistentChild, parentPrompt: string,
    env: NodeJS.ProcessEnv = process.env,
): void {
    const budget = registerOrganizationBudget(pi, "local-executor-cloud-specialist", parentPrompt, env);
    const shutdown = new AbortController();
    let issue: Issue | undefined;
    let issues = 0;
    let consultations = 0;
    let busy = false;
    let mixedConsultationBatch = false;
    const snapshot = () => ({ ...budget.snapshot(), consultations, issues, activeIssue: issue?.id ?? null, concurrency: 1 });
    const closeIssue = (current: Issue | undefined): Promise<void> => {
        if (!current) return Promise.resolve();
        current.failed = true;
        return current.closing ??= current.session?.close() ?? Promise.resolve();
    };
    const finish = async () => { shutdown.abort(); await closeIssue(issue); };
    pi.on("session_start", () => {
        const available = new Set(pi.getAllTools().map(tool => tool.name));
        const missing = LOCAL_TOOLS.filter(name => !available.has(name));
        if (missing.length) throw new Error(`LC Local Executor is missing tools: ${missing.join(", ")}`);
        pi.setActiveTools([...LOCAL_TOOLS]);
    });
    pi.on("before_agent_start", () => { mixedConsultationBatch = false; });
    pi.on("message_end", event => {
        if (event.message.role !== "assistant") return;
        const calls = event.message.content.filter(item => item.type === "toolCall");
        mixedConsultationBatch = calls.length > 1 && calls.some(item => item.name === "consult_cloud");
    });
    pi.on("tool_call", event => {
        const reason = budget.snapshot().stopReason;
        if (reason || shutdown.signal.aborted) return { block: true, terminate: true, reason: reason ?? "Local session has ended." };
        if (mixedConsultationBatch) return { block: true, reason: "Call consult_cloud alone after completing other task tools; mixed batches cannot execute." };
        if (!(LOCAL_TOOLS as readonly string[]).includes(event.toolName)) return { block: true, reason: "Local may use task tools and consult_cloud only." };
        if (busy) return { block: true, reason: "Wait for the active Cloud consultation before using task tools." };
    });
    pi.on("agent_settled", finish);
    pi.on("session_shutdown", finish);
    pi.registerTool({
        name: "consult_cloud", label: "Cloud specialist", executionMode: "sequential",
        description: "Ask a Cloud specialist to solve one concrete difficult subproblem. Cloud can read task files and publish candidate artifacts, but Local applies changes and runs checks. " +
            "Supply focused observations, node/path references, constraints, and the desired output. No prior failed attempt is required. " +
            "Omit follow_up for a new issue, which closes the previous Cloud context. To continue the current issue, supply its IDs, actions taken, and new evidence. " +
            "Call this tool alone. Consultations are sequential and share the task deadline; there is no consultation-count limit.",
        parameters: ConsultCloudParameters,
        async execute(toolCallId, params, signal, _onUpdate, ctx) {
            let current: Issue | undefined;
            let consultationId: string | undefined;
            let report: HelpReport | undefined;
            let protocolError: string | undefined;
            let specialistDetails: unknown;
            const started = performance.now();
            const failure = (reason: string) => ({
                content: [{ type: "text" as const, text: JSON.stringify({ issue_id: current?.id, consultation_id: consultationId, error: reason, ...(report ? { partial_report: report } : {}) }) }],
                isError: true,
                details: { issue_id: current?.id, consultation_id: consultationId, report, specialist: specialistDetails, duration_ms: performance.now() - started, organization: snapshot() },
            });
            const stop = budget.snapshot().stopReason;
            if (stop) return failure(stop);
            if (shutdown.signal.aborted) return failure("Local session has ended.");
            if (signal?.aborted) return failure("Consultation canceled before admission.");
            if (busy) return failure("Another consultation is active.");
            if (mixedConsultationBatch) return failure("Call consult_cloud alone after completing other tools.");
            let nodes: ReadonlySet<string>;
            let assignment;
            try {
                nodes = readTaskNodes(env);
                assignment = validateConsultation(params, nodes);
                const follow = assignment.follow_up;
                if (follow) {
                    if (!issue || issue.id !== follow.issue_id || issue.lastConsultation !== follow.previous_consultation) {
                        throw new Error("Follow-up must reference the current issue and its latest consultation.");
                    }
                    if (issue.failed) throw new Error("The previous Cloud session is closed; open a new issue with the relevant evidence.");
                    if (!follow.new_evidence.some(item => !issue!.evidence.has(item.trim()))) throw new Error("Follow-up requires new evidence, not a repeat of earlier observations.");
                }
            } catch (error) { return failure(String(error)); }
            busy = true;
            const consultationSignal = AbortSignal.any([budget.signal, shutdown.signal, ...(signal ? [signal] : [])]);
            try {
                if (!assignment.follow_up) {
                    await closeIssue(issue);
                    if (consultationSignal.aborted) throw new Error("Consultation canceled before starting a new issue.");
                    current = { id: `issue-${++issues}`, lastConsultation: "", evidence: new Set(), failed: false };
                    issue = current;
                } else current = issue!;
                consultationId = `consultation-${++consultations}`;
                current.lastConsultation = consultationId;
                for (const value of [...assignment.observations, ...(assignment.follow_up?.new_evidence ?? [])]) current.evidence.add(value.trim());
                current.session ??= createSpecialist();
                const outcome = await current.session.run({
                    toolCallId, ordinal: 1, role: "specialist", toolAccess: "workload",
                    task: JSON.stringify({ issue_id: current.id, consultation_id: consultationId, ...assignment }),
                    signal: consultationSignal,
                    onUsage: (usage, provider) => budget.account(usage, provider, ctx),
                    metadata: { phase: "consultation", issue_id: current.id, consultation_id: consultationId,
                        previous_consultation: assignment.follow_up?.previous_consultation ?? null, reason: assignment.reason },
                    onEvent(event) {
                        try {
                            const candidate = helpReportFromEvent(event, nodes);
                            if (!candidate) return;
                            if (report) throw new Error("More than one submit_help handoff in one consultation.");
                            report = candidate;
                        } catch (error) { protocolError = String(error); }
                    },
                }, ctx);
                specialistDetails = outcome.details;
                if (consultationSignal.aborted) throw new Error("Consultation canceled.");
                if (protocolError) throw new Error(protocolError);
                if (outcome.failed) throw new Error(outcome.text || "Cloud specialist failed.");
                if (!report) throw new Error("Cloud specialist stopped without submit_help; assistant prose is not a handoff.");
                return {
                    content: [{ type: "text" as const, text: JSON.stringify({ issue_id: current.id, consultation_id: consultationId, ...report }) }],
                    isError: false,
                    details: { issue_id: current.id, consultation_id: consultationId, report, specialist: specialistDetails, duration_ms: performance.now() - started, organization: snapshot() },
                };
            } catch (error) {
                let reason = String(error);
                try { await closeIssue(current ?? issue); } catch (cleanup) { reason += `; Cloud cleanup failed: ${String(cleanup)}`; }
                return failure(reason);
            } finally { busy = false; }
        },
    });
}
