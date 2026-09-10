import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { TokenUsage } from "./extensions/organization-budget.ts";

/** Policy request to the controlled child launcher; model/profile/cwd cannot be supplied by an agent. */
export interface ChildRequest {
	toolCallId: string;
	ordinal: number;
	role: string;
	task: string;
	toolAccess: "workload" | "read_only" | "none";
	signal: AbortSignal;
	onUsage: (usage: TokenUsage, provider?: string) => void;
	metadata: Record<string, unknown>;
}

/** Final child text and raw diagnostics; failed indicates a process or model failure. */
export interface ChildOutcome { text: string; failed: boolean; details?: unknown }

/** Dependency interface that starts an isolated child, forwards usage, and handles abort. */
export type ChildRunner = (request: ChildRequest, ctx: ExtensionContext) => Promise<ChildOutcome>;

