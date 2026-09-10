import { spawn } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { fileURLToPath } from "node:url";
import type { AgentToolResult } from "@earendil-works/pi-agent-core";
import type { Message } from "@earendil-works/pi-ai";
import {
	CONFIG_DIR_NAME,
	type ExtensionAPI,
	getAgentDir,
	withFileMutationQueue,
} from "@earendil-works/pi-coding-agent";
type AgentScope = "bundled" | "user" | "project" | "both";

interface AgentConfig {
	name: string;
	description: string;
	tools?: string[];
	model?: string;
	systemPrompt: string;
	source: "bundled" | "user" | "project";
	filePath: string;
}


import type { ChildRequest, ChildRunner } from "./child-contract.ts";

const BENCHMARK_MCP_EXTENSION_ENV = "AGBENCH_MCP_EXTENSION_FILE";
const BENCHMARK_MODEL_ENV = "AGBENCH_AGENT_MODEL";
const SUBAGENT_MODEL_ENV = "PI_SUBAGENT_MODEL";
const SUBAGENT_EVENT_FD_ENV = "AGBENCH_SUBAGENT_EVENT_FD";
const LOCAL_QWEN_EXTENSION = path.resolve(
	path.dirname(fileURLToPath(import.meta.url)),
	"./extensions/local.ts",
);
interface SubagentEventFrame {
	schema_version: 1;
	agent_id: string;
	parent_agent_id: "root";
	parent_tool_call_id: string;
	child_sequence: number;
	event: Record<string, unknown>;
}

class SubagentEventForwarder {
	private readonly stream: fs.WriteStream | null;
	private pending: Promise<void> = Promise.resolve();

	constructor() {
		const rawFd = process.env[SUBAGENT_EVENT_FD_ENV];
		if (rawFd === undefined) {
			this.stream = null;
			return;
		}

		const fd = Number(rawFd);
		if (!Number.isInteger(fd) || fd < 3) {
			throw new Error(`Invalid ${SUBAGENT_EVENT_FD_ENV}`);
		}

		this.stream = fs.createWriteStream("", {
			fd,
			autoClose: false,
		});
	}

	enqueue(frame: SubagentEventFrame): void {
		if (!this.stream) return;

		const line = `${JSON.stringify(frame)}\n`;
		this.pending = this.pending.then(
			() =>
				new Promise<void>((resolve, reject) => {
					this.stream?.write(line, "utf8", (error) => {
						if (error) reject(error);
						else resolve();
					});
				}),
		);
		void this.pending.catch(() => undefined);
	}

	async flush(): Promise<void> {
		await this.pending;
	}
}

const subagentEventForwarder = new SubagentEventForwarder();

interface UsageStats {
	input: number;
	output: number;
	cacheRead: number;
	cacheWrite: number;
	cost: number;
	contextTokens: number;
	turns: number;
}

interface SingleResult {
	agent: string;
	agentSource: "bundled" | "user" | "project" | "unknown";
	task: string;
	exitCode: number;
	messages: Message[];
	stderr: string;
	usage: UsageStats;
	model?: string;
	stopReason?: string;
	errorMessage?: string;
	step?: number;
}

interface SubagentDetails {
	mode: "single" | "parallel" | "chain";
	agentScope: AgentScope;
	projectAgentsDir: string | null;
	results: SingleResult[];
}

function getFinalOutput(messages: Message[]): string {
	for (let i = messages.length - 1; i >= 0; i--) {
		const msg = messages[i];
		if (msg.role === "assistant") {
			for (const part of msg.content) {
				if (part.type === "text") return part.text;
			}
		}
	}
	return "";
}

function isFailedResult(result: SingleResult): boolean {
	return result.exitCode !== 0 || result.stopReason === "error" || result.stopReason === "aborted";
}

function getResultOutput(result: SingleResult): string {
	if (isFailedResult(result)) {
		return result.errorMessage || result.stderr || getFinalOutput(result.messages) || "(no output)";
	}
	return getFinalOutput(result.messages) || "(no output)";
}

async function writePromptToTempFile(agentName: string, prompt: string): Promise<{ dir: string; filePath: string }> {
	const tmpDir = await fs.promises.mkdtemp(path.join(os.tmpdir(), "pi-subagent-"));
	const safeName = agentName.replace(/[^\w.-]+/g, "_");
	const filePath = path.join(tmpDir, `prompt-${safeName}.md`);
	await withFileMutationQueue(filePath, async () => {
		await fs.promises.writeFile(filePath, prompt, { encoding: "utf-8", mode: 0o600 });
	});
	return { dir: tmpDir, filePath };
}

function getPiInvocation(args: string[]): { command: string; args: string[] } {
	const currentScript = process.argv[1];
	const isBunVirtualScript = currentScript?.startsWith("/$bunfs/root/");
	if (currentScript && !isBunVirtualScript && fs.existsSync(currentScript)) {
		return { command: process.execPath, args: [currentScript, ...args] };
	}

	const execName = path.basename(process.execPath).toLowerCase();
	const isGenericRuntime = /^(node|bun)(\.exe)?$/.test(execName);
	if (!isGenericRuntime) {
		return { command: process.execPath, args };
	}

	return { command: "pi", args };
}

type OnUpdateCallback = (partial: AgentToolResult<SubagentDetails>) => void;

/** Start an isolated child, forward raw events, and wait for process exit before cleaning up its prompt on cancellation. */
async function runSingleAgent(
	defaultCwd: string,
	agents: AgentConfig[],
	parentToolCallId: string,
	childOrdinal: number,
	agentName: string,
	task: string,
	cwd: string | undefined,
	step: number | undefined,
	signal: AbortSignal | undefined,
	onUpdate: OnUpdateCallback | undefined,
	makeDetails: (results: SingleResult[]) => SubagentDetails,
	controls?: Pick<ChildRequest, "toolAccess" | "onUsage" | "metadata">,
	policy?: { id: string; childPrompt: string },
): Promise<SingleResult> {
	const agent = agents.find((a) => a.name === agentName);
	const childAgentId = `root/${parentToolCallId}/${childOrdinal}`;
	let childSequence = 0;
	const forwardChildEvent = (event: Record<string, unknown>) => {
		subagentEventForwarder.enqueue({
			schema_version: 1,
			agent_id: childAgentId,
			parent_agent_id: "root",
			parent_tool_call_id: parentToolCallId,
			child_sequence: ++childSequence,
			event,
		});
	};

	if (!agent) {
		const available = agents.map((a) => `"${a.name}"`).join(", ") || "none";
		return {
			agent: agentName,
			agentSource: "unknown",
			task,
			exitCode: 1,
			messages: [],
			stderr: `Unknown agent: "${agentName}". Available agents: ${available}.`,
			usage: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, cost: 0, contextTokens: 0, turns: 0 },
			step,
		};
	}

	const args: string[] = ["--mode", "json", "-p", "--no-session"];
	const benchmarkMcpExtension = process.env[BENCHMARK_MCP_EXTENSION_ENV];
	if (benchmarkMcpExtension || controls) {
		args.push(
			"--no-extensions",
			"--no-skills",
			"--no-prompt-templates",
			controls?.toolAccess === "none" ? "--no-tools" : "--no-builtin-tools",
		);
		if (controls?.toolAccess !== "none") {
			if (benchmarkMcpExtension) args.push("--extension", benchmarkMcpExtension);
			args.push("--extension", LOCAL_QWEN_EXTENSION);
		}
	}
	const selectedModel =
		process.env[SUBAGENT_MODEL_ENV] ?? agent.model ?? process.env[BENCHMARK_MODEL_ENV];
	if (selectedModel) args.push("--model", selectedModel);
	if (controls && process.env.PI_SUBAGENT_THINKING) args.push("--thinking", process.env.PI_SUBAGENT_THINKING);
	if (agent.tools && agent.tools.length > 0) args.push("--tools", agent.tools.join(","));
	if (controls && controls.toolAccess !== "workload") {
		args.push("--extension", path.join(path.dirname(fileURLToPath(import.meta.url)), "read-only.ts"));
	}

	let tmpPromptDir: string | null = null;
	let tmpPromptPath: string | null = null;

	const currentResult: SingleResult = {
		agent: agentName,
		agentSource: agent.source,
		task,
		exitCode: 0,
		messages: [],
		stderr: "",
		usage: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, cost: 0, contextTokens: 0, turns: 0 },
		model: selectedModel,
		step,
	};

	const emitUpdate = () => {
		if (onUpdate) {
			onUpdate({
				content: [{ type: "text", text: getFinalOutput(currentResult.messages) || "(running...)" }],
				details: makeDetails([currentResult]),
			});
		}
	};

	try {
		const childSystemPrompt = [agent.systemPrompt.trim(), policy?.childPrompt]
			.filter((prompt): prompt is string => Boolean(prompt))
			.join("\n\n");
		if (childSystemPrompt) {
			const tmp = await writePromptToTempFile(agent.name, childSystemPrompt);
			tmpPromptDir = tmp.dir;
			tmpPromptPath = tmp.filePath;
			args.push("--append-system-prompt", tmpPromptPath);
		}

		args.push(`Task: ${task}`);
		let wasAborted = false;

		const exitCode = await new Promise<number>((resolve) => {
			forwardChildEvent({
				type: "agbench.subagent_spawn_start",
				...controls?.metadata,
				tool_access: controls?.toolAccess ?? "workload",
				agent_name: agent.name,
				task_index: childOrdinal - 1,
				policy: policy?.id ?? null,
				model: selectedModel ?? null,
			});
			const invocation = getPiInvocation(args);
			const childEnvironment = { ...process.env };
			delete childEnvironment[SUBAGENT_EVENT_FD_ENV];
			delete childEnvironment.PI_CHILD_TOOL_ACCESS;
			if (controls && controls.toolAccess !== "workload") childEnvironment.PI_CHILD_TOOL_ACCESS = controls.toolAccess;
			if (controls?.toolAccess === "none") {
				for (const key of Object.keys(childEnvironment)) {
					if (key.startsWith("AGBENCH_")) delete childEnvironment[key];
				}
			}
			const proc = spawn(invocation.command, invocation.args, {
				cwd: cwd ?? defaultCwd,
				env: childEnvironment,
				shell: false,
				stdio: ["ignore", "pipe", "pipe"],
			});
			let killTimer: ReturnType<typeof setTimeout> | undefined;
			const killProc = () => {
				if (wasAborted || proc.exitCode !== null || proc.signalCode !== null) return;
				wasAborted = true;
				proc.kill("SIGTERM");
				// killed only indicates that a signal was sent, not that the child has exited.
				killTimer = setTimeout(() => {
					if (proc.exitCode === null && proc.signalCode === null) proc.kill("SIGKILL");
				}, 5000);
			};
			let buffer = "";
			let stderrBuffer = "";
			forwardChildEvent({
				type: "agbench.subagent_process_started",
				process_id: proc.pid,
			});

			const processLine = (line: string) => {
				if (!line.trim()) return;
				let event: Record<string, any>;
				try {
					event = JSON.parse(line);
				} catch {
					forwardChildEvent({
						type: "agbench.subagent_protocol_error",
						raw_line: line,
					});
					return;
				}
				forwardChildEvent(event);
				if (event.type === "message_end" && event.message) {
					const msg = event.message as Message;
					currentResult.messages.push(msg);

					if (msg.role === "assistant") {
						currentResult.usage.turns++;
						const usage = msg.usage;
						if (usage) {
							currentResult.usage.input += usage.input || 0;
							currentResult.usage.output += usage.output || 0;
							currentResult.usage.cacheRead += usage.cacheRead || 0;
							currentResult.usage.cacheWrite += usage.cacheWrite || 0;
							currentResult.usage.cost += usage.cost?.total || 0;
							currentResult.usage.contextTokens = usage.totalTokens || 0;
							controls?.onUsage(usage, msg.provider ?? selectedModel?.split("/")[0]);
						}
						if (!currentResult.model && msg.model) currentResult.model = msg.model;
						if (msg.stopReason) currentResult.stopReason = msg.stopReason;
						if (msg.errorMessage) currentResult.errorMessage = msg.errorMessage;
					}
					emitUpdate();
				}

				if (event.type === "tool_result_end" && event.message) {
					currentResult.messages.push(event.message as Message);
					emitUpdate();
				}
			};

			proc.stdout.on("data", (data) => {
				buffer += data.toString();
				const lines = buffer.split("\n");
				buffer = lines.pop() || "";
				for (const line of lines) processLine(line);
			});

			proc.stderr.on("data", (data) => {
				const text = data.toString();
				currentResult.stderr += text;
				stderrBuffer += text;
				const lines = stderrBuffer.split("\n");
				stderrBuffer = lines.pop() || "";
				for (const line of lines) {
					forwardChildEvent({
						type: "process.stderr",
						text: line.endsWith("\r") ? line.slice(0, -1) : line,
					});
				}
			});

			proc.on("close", (code, signalName) => {
				if (killTimer) clearTimeout(killTimer);
				signal?.removeEventListener("abort", killProc);
				if (buffer.trim()) processLine(buffer);
				if (stderrBuffer) {
					forwardChildEvent({
						type: "process.stderr",
						text: stderrBuffer,
					});
				}
				forwardChildEvent({
					type: "agbench.subagent_process_exit",
					exit_code: code,
					signal: signalName ?? null,
				});
				resolve(code ?? 1);
			});

			proc.on("error", (error) => {
				forwardChildEvent({
					type: "agbench.subagent_process_error",
					message: error.message,
				});
			});

			if (signal) {
				if (signal.aborted) killProc();
				else signal.addEventListener("abort", killProc, { once: true });
			}
		});

		currentResult.exitCode = exitCode;
		await subagentEventForwarder.flush();
		if (wasAborted) throw new Error("Subagent was aborted");
		return currentResult;
	} finally {
		if (tmpPromptPath)
			try {
				fs.unlinkSync(tmpPromptPath);
			} catch {
				/* ignore */
			}
		if (tmpPromptDir)
			try {
				fs.rmdirSync(tmpPromptDir);
			} catch {
				/* ignore */
			}
	}
}


/** Create an isolated child launcher with role prompts supplied by the architecture.
 * @param policyId Architecture policy identity for measurement; it does not select a scheduling policy.
 * @param profiles Mapping from role names to system prompts; undeclared roles are rejected.
 * @param childPrompt Architecture prompt addition shared by all children.
 * @returns Function that starts a child and returns its text and raw diagnostics.
 * @throws Throws Error for undeclared roles or canceled child processes.
 */
export function createChildRunner(policyId: string, profiles: Record<string, string>, childPrompt: string): ChildRunner {
    return async (request, ctx) => {
        if (!Object.hasOwn(profiles, request.role)) throw new Error(`Unknown architecture role: ${request.role}`);
        const profile: AgentConfig = {
            name: request.role, description: request.role, source: "bundled", filePath: "",
            systemPrompt: profiles[request.role],
        };
        const result = await runSingleAgent(
            ctx.cwd, [profile], request.toolCallId, request.ordinal, profile.name,
            request.task, undefined, undefined, request.signal, undefined,
            (results) => ({ mode: "single", agentScope: "bundled", projectAgentsDir: null, results }),
            { toolAccess: request.toolAccess, onUsage: request.onUsage, metadata: request.metadata },
            { id: policyId, childPrompt },
        );
        return { text: getResultOutput(result), failed: isFailedResult(result), details: result };
    };
}
