import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

/** Token counts reported by the provider; cached tokens count toward usage and explicitly enabled budgets. */
export interface TokenUsage {
	input?: number;
	output?: number;
	cacheRead?: number;
	cacheWrite?: number;
}

/** Read a positive integer policy limit.
 * @param env Fixed configuration environment.
 * @param name Variable name.
 * @param fallback Default value when unset.
 * @param maximum Maximum allowed value.
 * @returns Validated limit.
 * @throws Throws Error when the value is not a positive integer within the allowed range.
 */
export function readLimit(env: NodeJS.ProcessEnv, name: string, fallback: number, maximum = Number.MAX_SAFE_INTEGER): number {
	const value = env[name] === undefined ? fallback : Number(env[name]);
	if (!Number.isSafeInteger(value) || value < 1 || value > maximum) throw new Error(`Invalid ${name}`);
	return value;
}

/** Register shared parent/child budget hooks for one attempt.
 * @param pi Parent Pi API; do not register these hooks again in children.
 * @param policy Organization policy ID recorded in measurement.
 * @param parentPrompt Optional system prompt addition, which may include policy-specific limits.
 * @param env Fixed configuration using PI_AGENT_*.
 * @returns Child signal, live accounting callback, and auditable snapshot.
 * @throws Throws Error for invalid limits.
 * @remarks Only account for usage when token limits are unset; explicitly enabled limits apply after a response completes.
 */
export function registerOrganizationBudget(
	pi: ExtensionAPI, policy: string, parentPrompt = "", env: NodeJS.ProcessEnv = process.env,
) {
	const maxTokens = env.PI_AGENT_MAX_TOKENS === undefined ? null : readLimit(env, "PI_AGENT_MAX_TOKENS", 262144);
	const timeoutSeconds = readLimit(env, "PI_AGENT_TIMEOUT_SECONDS", 7200, 86400);
	const maxCloudTokens = env.PI_AGENT_MAX_CLOUD_TOKENS === undefined ? null : readLimit(env, "PI_AGENT_MAX_CLOUD_TOKENS", 65536);
	const controller = new AbortController();
	let localTokens = 0;
	let cloudTokens = 0;
	let startedAt: number | undefined;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let stopReason: string | undefined;
	const snapshot = () => ({ policy, tokens: localTokens + cloudTokens, localTokens, cloudTokens, maxTokens, maxCloudTokens, timeoutSeconds, stopReason });
	const clearTimer = () => { if (timer) clearTimeout(timer); timer = undefined; };
	const stop = (reason: string, ctx: ExtensionContext) => {
		if (!stopReason) {
			stopReason = reason;
			clearTimer();
			controller.abort();
			console.error(JSON.stringify({ type: "agbench.organization_budget", event: "stopped", ...snapshot() }));
		}
		ctx.abort();
	};
	const account = (usage: TokenUsage, provider: string | undefined, ctx: ExtensionContext) => {
		let total = 0;
		for (const key of ["input", "output", "cacheRead", "cacheWrite"] as const) {
			const value = usage[key];
			if (typeof value === "number" && Number.isFinite(value) && value > 0) total += value;
		}
		// Conservatively count usage without a provider as cloud usage to avoid bypassing the cloud cap.
		if (provider === "local") localTokens += total;
		else cloudTokens += total;
		if (maxTokens !== null && localTokens + cloudTokens >= maxTokens) stop("organization token budget exhausted", ctx);
		else if (maxCloudTokens !== null && cloudTokens >= maxCloudTokens) stop("cloud token budget exhausted", ctx);
	};
	pi.on("before_agent_start", (event, ctx) => {
		startedAt ??= performance.now();
		clearTimer();
		const remaining = timeoutSeconds * 1000 - (performance.now() - startedAt);
		if (remaining <= 0 || stopReason) stop(stopReason ?? "organization deadline exceeded", ctx);
		else timer = setTimeout(() => stop("organization deadline exceeded", ctx), remaining);
		return { systemPrompt: `${event.systemPrompt}\n\n${parentPrompt}\nOrganization budget: ${JSON.stringify(snapshot())}` };
	});
	pi.on("message_end", (event, ctx) => {
		if (event.message.role === "assistant") account(event.message.usage, event.message.provider ?? ctx.model?.provider, ctx);
	});
	pi.on("before_provider_request", (_event, ctx) => { if (stopReason) ctx.abort(); });
	pi.on("agent_settled", () => {
		clearTimer();
		console.error(JSON.stringify({ type: "agbench.organization_budget", event: "settled", ...snapshot() }));
	});
	pi.on("session_shutdown", () => { clearTimer(); controller.abort(); });
	return { signal: controller.signal, account, snapshot };
}

/** Register the Single-Agent organization budget.
 * @param pi Current Pi API.
 * @returns No return value; blocks further tool execution once the budget is exhausted.
 * @throws Throws Error for invalid PI_AGENT_* limits.
 */
export default function registerSingleAgentBudget(pi: ExtensionAPI): void {
	const budget = registerOrganizationBudget(pi, "single-agent");
	pi.on("tool_call", () => {
		const reason = budget.snapshot().stopReason;
		if (reason) return { block: true, terminate: true, reason };
	});
}
