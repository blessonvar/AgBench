import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { PersistentChild } from "../../runtime/pi/persistent-child.ts";
import { registerOrganizationBudget } from "../../runtime/pi/extensions/organization-budget.ts";
import { ConsultCloudParameters, ReportCheckParameters, helpReportFromEvent, readTaskNodes, validateConsultation, validateCheckReport, type Consultation, type HelpReport } from "./contract.ts";
import { RunCheckParameters, runCheck } from "./checks.ts";

const TASK_TOOLS = ["read", "bash", "edit", "write", "ls", "find", "grep"] as const;
/** Local execution tools plus optional consultation and explicit execution-time checks. */
export const LOCAL_TOOLS = [...TASK_TOOLS, "consult_cloud", "run_check", "report_check"] as const;
const CONSULTATION_POLICY = "review-v7";
type ReviewTrigger = "output_limit" | "check_failed";
interface Observation { tool_name: string; input: unknown; content: unknown; isError: boolean; }
interface Issue { id: string; session?: PersistentChild; closing?: Promise<void>; lastConsultation: string; failed: boolean; }

/** Register Local-led execution with mandatory Cloud review after truncation or a failed check.
 * @param pi Local Pi API; owns execution, checks, and final delivery.
 * @param createSpecialist Factory for a lazy Cloud session with LC-owned permissions and prompts.
 * @param parentPrompt Local role instructions.
 * @param env Shared deadline/accounting configuration and MCP node document; no call-count limit exists.
 * @param executeCheck Task-node check transport; injectable for offline boundary tests.
 * @returns No value; registers tools, review hooks, role guards, and cleanup.
 * @throws Invalid budget configuration prevents loading; invalid tool requests return errors.
 * @remarks Review failure aborts Local execution. Cloud proposals never constitute task verification.
 */
export function registerLocalCloud(
    pi: ExtensionAPI, createSpecialist: () => PersistentChild, parentPrompt: string,
    env: NodeJS.ProcessEnv = process.env, executeCheck: typeof runCheck = runCheck,
): void {
    const budget = registerOrganizationBudget(pi, "local-executor-cloud-specialist", parentPrompt, env);
    const shutdown = new AbortController();
    let issue: Issue | undefined;
    let issues = 0, consultations = 0, reviews = 0, recoveries = 0;
    let busy = false, reviewedThisTurn = false;
    let taskInstruction = "";
    let fatalReviewError: string | undefined;
    let observations: Observation[] = [];
    let truncatedContent: unknown;
    let pendingReview: { promise: Promise<Awaited<ReturnType<typeof review>>>; abort: AbortController;
        waitForCompaction: boolean; queued: boolean; compacting: boolean; compacted: boolean } | undefined;
    const snapshot = () => ({ ...budget.snapshot(), consultationPolicy: CONSULTATION_POLICY,
        consultations, issues, reviews, recoveries, activeIssue: issue?.id ?? null, concurrency: 1 });
    const stopReason = () => budget.snapshot().stopReason ?? fatalReviewError ?? (shutdown.signal.aborted ? "Local session has ended." : undefined);
    const closeIssue = (current: Issue | undefined): Promise<void> => {
        if (!current) return Promise.resolve();
        current.failed = true;
        return current.closing ??= current.session?.close() ?? Promise.resolve();
    };
    const finish = async () => {
        const pending = pendingReview;
        shutdown.abort(); pending?.abort.abort();
        if (pending) {
            const details = await pending.promise;
            console.error(JSON.stringify({ type: "agbench.lc.review", event: "not_resumed", review_id: details.review_id,
                reason: "recovery_ended_before_delivery", ...snapshot() }));
        }
        pendingReview = undefined; truncatedContent = undefined;
        await closeIssue(issue);
    };

    async function consult(toolCallId: string, params: Consultation, signal: AbortSignal | undefined,
        ctx: ExtensionContext, trigger?: ReviewTrigger, reviewId?: string) {
        let current: Issue | undefined;
        let consultationId: string | undefined;
        let report: HelpReport | undefined;
        let protocolError: string | undefined;
        let specialistDetails: unknown;
        const started = performance.now();
        let delta: Observation[] = [];
        const failure = (reason: string) => ({
            content: [{ type: "text" as const, text: JSON.stringify({ issue_id: current?.id, consultation_id: consultationId, error: reason, ...(report ? { partial_report: report } : {}) }) }],
            isError: true,
            details: { issue_id: current?.id, consultation_id: consultationId, report, specialist: specialistDetails, duration_ms: performance.now() - started, trigger: trigger ?? "on_demand", review_id: reviewId ?? null, organization: snapshot() },
        });
        const stop = stopReason();
        if (stop) return failure(stop);
        if (shutdown.signal.aborted) return failure("Local session has ended.");
        if (signal?.aborted) return failure("Consultation canceled before admission.");
        if (busy) return failure("Another consultation is active.");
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
            }
        } catch (error) { return failure(String(error)); }
        busy = true;
        const consultationSignal = AbortSignal.any([budget.signal, shutdown.signal, ...(signal ? [signal] : [])]);
        try {
            if (!issue || issue.failed) {
                await closeIssue(issue);
                if (consultationSignal.aborted) throw new Error("Consultation canceled before starting a new issue.");
                current = { id: `issue-${++issues}`, lastConsultation: "", failed: false };
                issue = current;
            } else current = issue!;
            const previousConsultation = current.lastConsultation;
            delta = observations.splice(0);
            consultationId = `consultation-${++consultations}`;
            current.lastConsultation = consultationId;
            current.session ??= createSpecialist();
            const outcome = await current.session.run({
                toolCallId, ordinal: 1, role: "specialist", toolAccess: "workload",
                task: JSON.stringify({ issue_id: current.id, consultation_id: consultationId, ...assignment,
                    ...(!previousConsultation ? { task_instruction: taskInstruction } : {}), observations: delta,
                    previous_consultation: previousConsultation || null }),
                signal: consultationSignal,
                onUsage: (usage, provider) => budget.account(usage, provider, ctx),
                metadata: { phase: trigger ? "review" : "consultation", trigger: trigger ?? "on_demand", review_id: reviewId ?? null, issue_id: current.id, consultation_id: consultationId,
                    previous_consultation: previousConsultation || null, consultation_policy: CONSULTATION_POLICY },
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
                details: { issue_id: current.id, consultation_id: consultationId, report, specialist: specialistDetails, duration_ms: performance.now() - started, trigger: trigger ?? "on_demand", review_id: reviewId ?? null, organization: snapshot() },
            };
        } catch (error) {
            observations.unshift(...delta);
            let reason = String(error);
            try { await closeIssue(current ?? issue); } catch (cleanup) { reason += `; Cloud cleanup failed: ${String(cleanup)}`; }
            return failure(reason);
        } finally { busy = false; }
    }

    async function review(reason: ReviewTrigger, evidence: Record<string, unknown>, ctx: ExtensionContext,
        signal?: AbortSignal, parentToolCallId?: string) {
        const reviewId = `review-${++reviews}`;
        if (reason === "output_limit") recoveries++;
        console.error(JSON.stringify({ type: "agbench.lc.review", event: "started", review_id: reviewId, reason, ...snapshot() }));
        const result = await consult(parentToolCallId ?? reviewId, {
            question: reason === "output_limit"
                ? "The Local response reached its output limit. Review the available progress and unfinished response; recommend the next concrete action and how to check its result."
                : "An execution-time check failed. Review the actual evidence, diagnose likely causes, and recommend a concrete repair or discriminating check and how to assess its result.",
            context: JSON.stringify({ kind: reason, ...evidence }),
        }, signal, ctx, reason, reviewId);
        const details = { review_id: reviewId, reason, trigger: reason, result, ...snapshot() };
        console.error(JSON.stringify({ type: "agbench.lc.review", event: "finished", review_id: reviewId,
            reason, isError: result.isError, ...(result.isError ? { error: result.content } : {}), issue_id: result.details.issue_id, consultation_id: result.details.consultation_id, ...snapshot() }));
        if (result.isError) {
            fatalReviewError = "Mandatory Cloud review failed; Local execution cannot resume.";
            ctx.abort();
        }
        return details;
    }

    pi.on("session_start", () => {
        const available = new Set(pi.getAllTools().map(tool => tool.name));
        const missing = LOCAL_TOOLS.filter(name => !available.has(name));
        if (missing.length) throw new Error(`LC Local Executor is missing tools: ${missing.join(", ")}`);
        pi.setActiveTools([...LOCAL_TOOLS]);
    });
    pi.on("before_agent_start", event => { if (!taskInstruction && event.prompt) taskInstruction = event.prompt; });
    pi.on("tool_call", event => {
        const reason = stopReason();
        if (reason) return { block: true, terminate: true, reason };
        if (busy || reviewedThisTurn) return { block: true,
            reason: "Cloud review must be read before choosing another action. Reconsider this operation on the next turn." };
        if (!(LOCAL_TOOLS as readonly string[]).includes(event.toolName)) return { block: true,
            reason: "Local may use task tools, execution-time checks, and consult_cloud only." };
    });
    pi.on("tool_result", event => {
        if ((TASK_TOOLS as readonly string[]).includes(event.toolName)) observations.push({
            tool_name: event.toolName, input: event.input, content: event.content, isError: event.isError,
        });
    });
    pi.on("message_end", async (event, ctx) => {
        if (event.message.role === "custom" && event.message.customType === "agbench.lc.review_wait") {
            const pending = pendingReview;
            if (!pending) return;
            const abort = () => pending.abort.abort();
            ctx.signal?.addEventListener("abort", abort, { once: true });
            if (ctx.signal?.aborted) abort();
            const details = await pending.promise;
            ctx.signal?.removeEventListener("abort", abort);
            pendingReview = undefined;
            if (pending.compacting && !pending.compacted) fatalReviewError = "Required Local compaction did not complete.";
            if (stopReason() || ctx.signal?.aborted) ctx.abort();
            return { message: { ...event.message, customType: "agbench.lc.review",
                content: stopReason() ?? ("Mandatory Cloud review:\n" + details.result.content.map(block => block.text).join("\n") +
                    "\nUse the advice, take the next concrete action, and check its result locally. The original deadline still applies."), details } };
        }
        const message = event.message;
        if (message.role !== "assistant" || message.stopReason !== "length") return;
        const discarded = message.content.flatMap((content, index) => content.type === "toolCall" ? [{ index, content }] : []);
        if (!discarded.length) return;
        truncatedContent = structuredClone(message.content);
        console.error(JSON.stringify({ type: "agbench.lc.truncated_response", event: "tool_calls_discarded",
            assistant: { provider: message.provider, model: message.model, responseId: message.responseId,
                timestamp: message.timestamp, stopReason: message.stopReason, usage: message.usage }, tool_calls: discarded }));
        // Pi never executes truncated calls, but their synthetic failures keep its tool loop running.
        // Preserve usage and the original review evidence while allowing agent_end and compaction.
        return { message: { ...message, content: message.content.filter(content => content.type !== "toolCall") } };
    });
    pi.on("turn_end", (event, ctx) => {
        reviewedThisTurn = false;
        const unfinishedResponse = truncatedContent;
        truncatedContent = undefined;
        if (stopReason() || budget.signal.aborted || ctx.signal?.aborted || event.message.role !== "assistant") return;
        if (event.message.stopReason !== "length") return;
        const abort = new AbortController();
        // Capture evidence before the native compactor changes Local history; do not await Cloud here.
        const evidence = { unfinished_response: structuredClone(unfinishedResponse ?? event.message.content) };
        pendingReview = { promise: review("output_limit", evidence, ctx,
            AbortSignal.any([abort.signal, ...(ctx.signal ? [ctx.signal] : [])])), abort,
            waitForCompaction: !!ctx.model && event.message.provider === ctx.model.provider
                && event.message.model === ctx.model.id && event.message.usage.output < ctx.model.maxTokens,
            queued: false, compacting: false, compacted: false };
    });
    function queueReview(ctx: ExtensionContext) {
        const pending = pendingReview;
        if (!pending || pending.queued || stopReason() || budget.signal.aborted || ctx.signal?.aborted) return;
        pending.queued = true;
        // The custom message is resolved before model inference, after native compaction has finished.
        pi.sendMessage({ customType: "agbench.lc.review_wait", display: false, content: "Awaiting Cloud review.", details: {} }, { deliverAs: "steer" });
    }
    pi.on("agent_end", (_event, ctx) => {
        if (pendingReview && !pendingReview.waitForCompaction) queueReview(ctx);
    });
    pi.on("session_before_compact", event => {
        if (!pendingReview) return;
        pendingReview.compacting = true;
        const pending = pendingReview;
        event.signal.addEventListener("abort", () => pending.abort.abort(), { once: true });
        console.error(JSON.stringify({ type: "agbench.lc.recovery", event: "compaction_started", ...snapshot() }));
    });
    pi.on("session_compact", (_event, ctx) => {
        if (!pendingReview) return;
        pendingReview.compacted = true;
        console.error(JSON.stringify({ type: "agbench.lc.recovery", event: "compaction_finished", ...snapshot() }));
        queueReview(ctx);
    });
    pi.on("before_provider_request", (_event, ctx) => { if (stopReason()) ctx.abort(); });
    pi.on("agent_settled", finish);
    pi.on("session_shutdown", finish);

    pi.registerTool({
        name: "consult_cloud", label: "Cloud consultation", executionMode: "sequential",
        description: "Ask Cloud for reasoning, diagnosis, or candidate code when help would be useful. " +
            "Cloud can read task files; you execute and check its proposals locally. Only question is required; context and input_refs are optional. " +
            "The same Cloud conversation is reused throughout this task; optional follow_up must match its latest identifiers. " +
            "Actions depending on the reply must wait for the next turn. There is no consultation-count limit.",
        parameters: ConsultCloudParameters,
        execute: (id, params, signal, _update, ctx) => consult(id, params, signal, ctx),
    });
    pi.registerTool({
        name: "run_check", label: "Run execution-time check", executionMode: "sequential",
        description: "Run a compilation, test, candidate program, or public requirement check on a task node. " +
            "Use this instead of bash when checking your work. Nonzero exit triggers mandatory Cloud review before you continue. " +
            "Use assertions or nonzero exits for failed constraints; if the command exits zero but its output shows a failed requirement, call report_check with status failed. " +
            "A passed command is not proof of task success. Run this alone, then use its actual result to choose your next action. Never access the private Verifier.",
        parameters: RunCheckParameters,
        async execute(id, params, signal, _update, ctx) {
            const reason = stopReason();
            if (reason) throw new Error(reason);
            const combined = AbortSignal.any([budget.signal, shutdown.signal, ...(signal ? [signal] : [])]);
            const started = performance.now();
            const check = await executeCheck(params, combined, env);
            const checkDurationMs = performance.now() - started;
            observations.push({ tool_name: "run_check", input: params, content: check.output, isError: check.status === "failed" });
            const reviewed = check.status === "failed" ? await review("check_failed", { check }, ctx, combined, id) : undefined;
            if (reviewed) reviewedThisTurn = true;
            return { content: [{ type: "text", text: JSON.stringify({ check, ...(reviewed ? { review: reviewed.result.isError ? { error: reviewed.result.content[0].text } : reviewed.result.details.report } : {}) }) }],
                isError: reviewed?.result.isError ?? false,
                details: { check, check_duration_ms: checkDurationMs, ...(reviewed ? { review: reviewed.result, review_id: reviewed.review_id } : {}), organization: snapshot() } };
        },
    });
    pi.registerTool({
        name: "report_check", label: "Report execution-time check", executionMode: "sequential",
        description: "Report the actual result of a public execution-time check. Use status failed when observed outputs or metrics violate requirements even if a command exited zero. " +
            "Describe the expected and observed result in summary, with optional input_refs. A failed report always triggers Cloud review. " +
            "This records your assessment, not the private Verifier's result. Call this alone; decide your next action after reading the review.",
        parameters: ReportCheckParameters,
        async execute(id, params, signal, _update, ctx) {
            const reason = stopReason();
            if (reason) throw new Error(reason);
            const declared = validateCheckReport(params, readTaskNodes(env));
            const check = { ...declared, source: "local_report" };
            const reviewed = check.status === "failed" ? await review("check_failed", { check }, ctx, signal, id) : undefined;
            if (reviewed) reviewedThisTurn = true;
            return { content: [{ type: "text", text: JSON.stringify({ check, ...(reviewed ? { review: reviewed.result.isError ? { error: reviewed.result.content[0].text } : reviewed.result.details.report } : {}) }) }],
                isError: reviewed?.result.isError ?? false,
                details: { check, ...(reviewed ? { review: reviewed.result, review_id: reviewed.review_id } : {}), organization: snapshot() } };
        },
    });
}
