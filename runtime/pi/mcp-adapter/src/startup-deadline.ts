import type { RequestOptions } from "@modelcontextprotocol/sdk/shared/protocol.js";

const DEADLINE_ENV = "AGBENCH_PI_STARTUP_DEADLINE_NS";
const STANDALONE_BUDGET_NS = 120_000_000_000n;

/**
 * Consume the Runner monotonic deadline so subagents cannot inherit an expired root budget.
 * @returns A nanosecond deadline on the same Linux kernel CLOCK_MONOTONIC clock;
 * standalone extensions/probes without a deadline receive an independent 120s budget.
 * @throws Error if the deadline format is invalid.
 */
export function consumeStartupDeadline(): bigint {
	const raw = process.env[DEADLINE_ENV];
	delete process.env[DEADLINE_ENV];
	if (raw === undefined) return process.hrtime.bigint() + STANDALONE_BUDGET_NS;
	if (!/^[1-9][0-9]*$/.test(raw)) throw new Error("Invalid Pi startup deadline");
	return BigInt(raw);
}

/**
 * Compute the remaining shared budget for MCP initialization/listTools.
 * @param deadlineNs The consumeStartupDeadline result shared by all nodes/pages.
 * @returns An SDK timeout and AbortSignal with the same remaining budget; not for tool execution.
 * @throws Error when the budget is exhausted, before another request can be sent.
 */
export function startupRequestOptions(deadlineNs: bigint): RequestOptions {
	const remainingNs = deadlineNs - process.hrtime.bigint();
	if (remainingNs <= 0n) throw new Error("Pi MCP startup deadline exceeded");
	const timeout = Math.ceil(Number(remainingNs) / 1_000_000);
	return { timeout, signal: AbortSignal.timeout(timeout) };
}
