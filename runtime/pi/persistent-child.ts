import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { ChildOutcome, ChildRequest } from "./child-contract.ts";

/** Fixed persistent child configuration; extensions come only from the architecture, never model arguments. */
export interface PersistentChildOptions {
	policyId: string;
	role: string;
	systemPrompt: string;
	extensions: string[];
	startupTimeoutMs?: number;
	shutdownTimeoutMs?: number;
}

/** One stage request; onEvent receives raw Pi events synchronously without replaying earlier stage messages. */
export interface PersistentChildRequest extends ChildRequest {
	onEvent?: (event: Record<string, any>) => void;
}

/** Reuse an in-memory session sequentially; it cannot restart after close or external cancellation. */
export interface PersistentChild {
	run(request: PersistentChildRequest, ctx: ExtensionContext): Promise<ChildOutcome>;
	close(): Promise<void>;
}

function deferred<T>() {
	let resolve!: (value: T) => void;
	let reject!: (error: Error) => void;
	const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
	void promise.catch(() => undefined);
	return { promise, resolve, reject };
}

/** Create a lazy Pi RPC session that preserves its process and context across stages.
 * @param options Fixed role, prompt, explicit executor extensions, and bounded startup/shutdown timeouts.
 * @returns Sequential stage execution via run and idempotent close; run completes only after agent_settled.
 * @throws Rejects invalid configuration, concurrent calls, protocol errors, startup timeout, or external cancellation; never silently replaces the session.
 * @remarks Each request.signal must inherit the organization deadline. An internal stage handoff abort does not close the session.
 */
export function createPersistentChild(options: PersistentChildOptions): PersistentChild {
	const startupTimeout = options.startupTimeoutMs ?? 120_000;
	const shutdownTimeout = options.shutdownTimeoutMs ?? 5_000;
	for (const timeout of [startupTimeout, shutdownTimeout]) {
		if (!Number.isSafeInteger(timeout) || timeout < 1) throw new Error("Invalid persistent child timeout");
	}
	if (!options.policyId || !options.role || !options.systemPrompt.trim()) throw new Error("Invalid persistent child profile");
	const selectedModel = process.env.PI_SUBAGENT_MODEL ?? process.env.AGBENCH_AGENT_MODEL;
	const eventFd = process.env.AGBENCH_SUBAGENT_EVENT_FD;
	if (eventFd !== undefined && (!Number.isInteger(Number(eventFd)) || Number(eventFd) < 3)) {
		throw new Error("Invalid AGBENCH_SUBAGENT_EVENT_FD");
	}
	const stream = eventFd === undefined ? null : fs.createWriteStream("", { fd: Number(eventFd), autoClose: false });
	let writes = Promise.resolve();
	stream?.on("error", (error) => { void terminate(error).catch(() => undefined); });
	let proc: ChildProcessWithoutNullStreams | undefined;
	let promptDirectory: string | undefined;
	let startCwd: string | undefined;
	let agentId: string | undefined;
	let sequence = 0;
	let commandSequence = 0;
	let lastRequest: PersistentChildRequest | undefined;
	let active: { request: PersistentChildRequest; settled: ReturnType<typeof deferred<void>>; messages: any[]; stderr: string; stopReason?: string; errorMessage?: string; usage: Record<string, number> } | undefined;
	let fatal: Error | undefined;
	let closing: Promise<void> | undefined;
	let started = false;
	let exited = false;
	const exit = deferred<void>();
	const pending = new Map<string, { command: string; result: ReturnType<typeof deferred<Record<string, any>>>; timer: ReturnType<typeof setTimeout> }>();

	function forward(event: Record<string, any>) {
		const request = active?.request ?? lastRequest;
		if (!stream || !agentId || !request) return;
		const frame = { schema_version: 1, agent_id: agentId, parent_agent_id: "root", parent_tool_call_id: request.toolCallId, child_sequence: ++sequence, event };
		writes = writes.then(() => new Promise<void>((resolve, reject) => {
			stream.write(`${JSON.stringify(frame)}\n`, (error) => error ? reject(error) : resolve());
		}));
		void writes.catch((error) => { void terminate(error).catch(() => undefined); });
	}

	function command(type: string, data: Record<string, unknown> = {}, timeout = startupTimeout) {
		const id = `persistent-${++commandSequence}`;
		const result = deferred<Record<string, any>>();
		const timer = setTimeout(() => {
			pending.delete(id);
			result.reject(new Error(`Persistent child RPC ${type} timed out`));
		}, timeout);
		pending.set(id, { command: type, result, timer });
		proc!.stdin.write(`${JSON.stringify({ id, type, ...data })}\n`, (error) => {
			if (!error) return;
			clearTimeout(timer);
			pending.delete(id);
			result.reject(error);
		});
		return result.promise;
	}

	async function waitForExit(timeout: number) {
		let timer: ReturnType<typeof setTimeout> | undefined;
		try {
			await Promise.race([exit.promise, new Promise<void>((resolve) => { timer = setTimeout(resolve, timeout); })]);
		} finally { if (timer) clearTimeout(timer); }
	}

	function terminate(reason: Error): Promise<void> {
		fatal ??= reason;
		if (closing) return closing;
		closing = (async () => {
			try {
				if (proc && !exited) {
					// Propagate RPC abort to MCP cancellation first; escalate process signals only if the child is unresponsive.
					await command("abort", {}, shutdownTimeout).catch(() => undefined);
					if (!exited) proc.stdin.end();
					await waitForExit(shutdownTimeout);
					if (!exited) { proc.kill("SIGTERM"); await waitForExit(shutdownTimeout); }
					if (!exited) { proc.kill("SIGKILL"); await waitForExit(shutdownTimeout); }
					if (!exited) throw new Error("Persistent child did not exit after SIGKILL");
				}
				await writes;
			} finally {
				for (const { result, timer } of pending.values()) { clearTimeout(timer); result.reject(fatal!); }
				pending.clear();
				active?.settled.reject(fatal!);
				if (promptDirectory) await fs.promises.rm(promptDirectory, { recursive: true, force: true });
			}
		})();
		void closing.catch(() => undefined);
		return closing;
	}

	function processEvent(event: Record<string, any>) {
		forward(event);
		if (event.type === "response") {
			const waiter = pending.get(event.id);
			if (!waiter || event.command !== waiter.command || typeof event.success !== "boolean") {
				throw new Error("Unexpected persistent child RPC response");
			}
			clearTimeout(waiter.timer);
			pending.delete(event.id);
			if (event.success) waiter.result.resolve(event);
			else waiter.result.reject(new Error(`Persistent child RPC ${event.command}: ${event.error ?? "failed"}`));
			return;
		}
		if (event.type === "extension_error") throw new Error(`Persistent child extension failed: ${event.error}`);
		if (event.type === "extension_ui_request") throw new Error("Persistent child cannot request interactive UI");
		if (!active) return;
		if (event.type === "message_end" && event.message) {
			const message = event.message;
			active.messages.push(message);
			if (message.role === "assistant") {
				active.stopReason = message.stopReason;
				active.errorMessage = message.errorMessage;
				active.usage.turns++;
				if (message.usage) account(message.usage, message.provider);
			}
		}
		if (event.type === "compaction_end" && event.result?.usage) account(event.result.usage);
		active.request.onEvent?.(event);
		if (event.type === "agent_settled") active.settled.resolve();
	}

	function account(usage: Record<string, any>, provider?: string) {
		if (!active) return;
		for (const key of ["input", "output", "cacheRead", "cacheWrite"] as const) active.usage[key] += usage[key] || 0;
		active.usage.cost += usage.cost?.total || 0;
		active.request.onUsage(usage, provider ?? selectedModel?.split("/")[0]);
	}

	async function start(ctx: ExtensionContext, request: PersistentChildRequest) {
		started = true;
		startCwd = ctx.cwd;
		agentId = `root/${request.toolCallId}/${request.ordinal}`;
		promptDirectory = await fs.promises.mkdtemp(path.join(os.tmpdir(), "pi-persistent-child-"));
		const promptFile = path.join(promptDirectory, "system.md");
		await fs.promises.writeFile(promptFile, options.systemPrompt, { mode: 0o600 });
		if (fatal) throw fatal;
		const root = path.dirname(fileURLToPath(import.meta.url));
		const args = [fileURLToPath(new URL("./cli.js", import.meta.resolve("@earendil-works/pi-coding-agent"))),
			"--mode", "rpc", "--no-session", "--no-extensions", "--no-skills", "--no-prompt-templates", "--no-builtin-tools",
			"--append-system-prompt", promptFile];
		if (selectedModel) args.push("--model", selectedModel);
		if (process.env.PI_SUBAGENT_THINKING) args.push("--thinking", process.env.PI_SUBAGENT_THINKING);
		if (process.env.AGBENCH_MCP_EXTENSION_FILE) args.push("--extension", process.env.AGBENCH_MCP_EXTENSION_FILE);
		args.push("--extension", path.join(root, "extensions/local.ts"));
		for (const extension of options.extensions) args.push("--extension", extension);
		const env = { ...process.env };
		delete env.AGBENCH_SUBAGENT_EVENT_FD;
		delete env.PI_CHILD_TOOL_ACCESS;
		delete env.AGBENCH_PI_STARTUP_DEADLINE_FILE;
		env.AGBENCH_PI_STARTUP_DEADLINE_NS = String(process.hrtime.bigint() + BigInt(startupTimeout) * 1_000_000n);
		forward({ type: "agbench.subagent_spawn_start", ...request.metadata, agent_name: options.role, policy: options.policyId, model: selectedModel ?? null, tool_access: "workload", persistent: true });
		proc = spawn(process.execPath, args, { cwd: ctx.cwd, env, shell: false, stdio: ["pipe", "pipe", "pipe"] });
		forward({ type: "agbench.subagent_process_started", process_id: proc.pid });
		let buffer = "";
		let stderrBuffer = "";
		proc.stdout.on("data", (data) => {
			buffer += data.toString();
			let newline: number;
			while ((newline = buffer.indexOf("\n")) !== -1) {
				const line = buffer.slice(0, newline); buffer = buffer.slice(newline + 1);
				if (!line.trim()) continue;
				try {
					const event = JSON.parse(line);
					if (!event || typeof event !== "object" || typeof event.type !== "string") throw new Error("Invalid persistent child RPC event");
					processEvent(event);
				} catch (error) {
					forward({ type: "agbench.subagent_protocol_error", message: String(error) });
					void terminate(error instanceof Error ? error : new Error(String(error))).catch(() => undefined);
				}
			}
		});
		proc.stdout.on("end", () => {
			if (!fatal) void terminate(new Error("Persistent child RPC output ended unexpectedly")).catch(() => undefined);
		});
		proc.stderr.on("data", (data) => {
			const value = data.toString();
			if (active) active.stderr += value;
			stderrBuffer += value;
			const lines = stderrBuffer.split("\n"); stderrBuffer = lines.pop() ?? "";
			for (const line of lines) forward({ type: "process.stderr", text: line.replace(/\r$/, "") });
		});
		proc.stdin.on("error", (error) => { void terminate(error).catch(() => undefined); });
		proc.on("error", (error) => { void terminate(error).catch(() => undefined); });
		proc.on("close", (code, signal) => {
			exited = true;
			if (stderrBuffer) forward({ type: "process.stderr", text: stderrBuffer });
			forward({ type: "agbench.subagent_process_exit", exit_code: code, signal: signal ?? null });
			fatal ??= new Error(`Persistent child exited unexpectedly (${code ?? signal})`);
			for (const { result, timer } of pending.values()) { clearTimeout(timer); result.reject(fatal); }
			pending.clear();
			active?.settled.reject(fatal);
			exit.resolve();
		});
		await command("get_state");
		await command("set_auto_compaction", { enabled: true });
	}

	return {
		async run(request, ctx) {
			if (fatal) throw fatal;
			if (active) throw new Error("Persistent child only accepts one active stage");
			if (request.role !== options.role || request.toolAccess !== "workload") throw new Error("Persistent child role/tool access mismatch");
			if (startCwd !== undefined && ctx.cwd !== startCwd) throw new Error("Persistent child workspace cannot change");
			if (request.signal.aborted) { await terminate(new Error("Persistent child was aborted")); throw fatal; }
			active = { request, settled: deferred<void>(), messages: [], stderr: "", usage: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, cost: 0, turns: 0 } };
			lastRequest = request;
			const stage = active;
			const abort = () => { void terminate(new Error("Persistent child was aborted")).catch(() => undefined); };
			request.signal.addEventListener("abort", abort, { once: true });
			try {
				if (!started) await start(ctx, request);
				if (fatal) throw fatal;
				forward({ type: "agbench.subagent_stage_start", ...request.metadata, task_index: request.ordinal - 1 });
				await command("prompt", { message: request.task });
				await stage.settled.promise;
				if (fatal) throw fatal;
				await writes;
				const final = [...stage.messages].reverse().find((message) => message.role === "assistant");
				const text = final?.content?.filter((part: any) => part.type === "text").map((part: any) => part.text).join("\n") ?? "";
				return { text, failed: stage.stopReason === "error", details: { agent_id: agentId, messages: stage.messages, stderr: stage.stderr, usage: stage.usage, model: selectedModel, stopReason: stage.stopReason, errorMessage: stage.errorMessage } };
			} catch (error) {
				await terminate(error instanceof Error ? error : new Error(String(error)));
				throw fatal;
			} finally {
				request.signal.removeEventListener("abort", abort);
				active = undefined;
				if (fatal && promptDirectory) await fs.promises.rm(promptDirectory, { recursive: true, force: true });
			}
		},
		close() { return terminate(new Error("Persistent child is closed")); },
	};
}
