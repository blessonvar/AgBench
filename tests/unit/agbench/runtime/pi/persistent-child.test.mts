import assert from "node:assert/strict";
import childProcess from "node:child_process";
import { EventEmitter } from "node:events";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { syncBuiltinESMExports } from "node:module";
import { PassThrough } from "node:stream";
import test from "node:test";
import { createPersistentChild, type PersistentChildRequest } from "../../../../../runtime/pi/persistent-child.ts";

const context = { cwd: "/fixture" } as any;
const profile = { policyId: "cloud-planner", role: "executor", systemPrompt: "Persistent Local Executor", extensions: ["/fixture/executor.ts"], startupTimeoutMs: 100, shutdownTimeoutMs: 10 };
const tick = () => new Promise<void>((resolve) => setImmediate(resolve));
const message = (text: string, stopReason = "stop") => ({ type: "message_end", message: {
	role: "assistant", provider: "local", model: "fixture", content: [{ type: "text", text }], stopReason,
	usage: { input: 5, output: 2, cacheRead: 1, cacheWrite: 0, cost: { total: 0 } },
} });
function request(toolCallId: string, extra: Partial<PersistentChildRequest> = {}): PersistentChildRequest {
	return { toolCallId, ordinal: 1, role: "executor", task: toolCallId, toolAccess: "workload", signal: new AbortController().signal, onUsage() {}, metadata: { stage_id: toolCallId }, ...extra };
}

function harness(t: any, behavior: (command: any, proc: any) => void, controls: { ignoreEnd?: boolean; ignoreSignals?: boolean } = {}) {
	const invocations: any[] = [];
	const commands: any[] = [];
	const signals: string[] = [];
	const processes: any[] = [];
	const spawn = t.mock.method(childProcess, "spawn", ((_program: string, args: string[], options: any) => {
		const proc = Object.assign(new EventEmitter(), {
			stdout: new PassThrough(), stderr: new PassThrough(), stdin: new PassThrough(), pid: 234,
			exitCode: null as number | null, signalCode: null as string | null, killed: false,
			write(event: any) { this.stdout.write(`${JSON.stringify(event)}\n`); },
			end(code: number | null = 0, signal: string | null = null) {
				if (this.exitCode !== null || this.signalCode !== null) return;
				this.exitCode = code; this.signalCode = signal; this.emit("close", code, signal);
			},
			kill(signal: string) {
				signals.push(signal); this.killed = true;
				if (!controls.ignoreSignals || signal === "SIGKILL") this.end(null, signal);
				return true;
			},
		});
		invocations.push({ args, options, prompt: fs.readFileSync(args[args.indexOf("--append-system-prompt") + 1], "utf8") });
		processes.push(proc);
		proc.stdin.on("data", (data: Buffer) => {
			for (const line of data.toString().trim().split("\n")) {
				const command = JSON.parse(line); commands.push(command);
				queueMicrotask(() => behavior(command, proc));
			}
		});
		proc.stdin.on("finish", () => { if (!controls.ignoreEnd) proc.end(); });
		return proc;
	}) as any);
	syncBuiltinESMExports();
	t.after(() => { spawn.mock.restore(); syncBuiltinESMExports(); });
	return { commands, invocations, processes, signals };
}
function acknowledge(command: any, proc: any) { proc.write({ id: command.id, type: "response", command: command.type, success: true }); }

test("two stages retain one process,stable identity,continuous event sequence,and per-stage parent/usage", async (t) => {
	const directory = fs.mkdtempSync(path.join(os.tmpdir(), "agbench-persistent-events-"));
	const target = path.join(directory, "events.jsonl");
	const fd = fs.openSync(target, "w");
	const previous = { ...process.env };
	Object.assign(process.env, { AGBENCH_SUBAGENT_EVENT_FD: String(fd), AGBENCH_MCP_EXTENSION_FILE: "/fixture/mcp.ts", PI_SUBAGENT_MODEL: "local/fixture", PI_SUBAGENT_THINKING: "medium", PI_CHILD_TOOL_ACCESS: "none", AGBENCH_PI_STARTUP_DEADLINE_NS: "1", AGBENCH_PI_STARTUP_DEADLINE_FILE: "/fixture/expired.json" });
	t.after(() => { process.env = previous; fs.closeSync(fd); fs.rmSync(directory, { recursive: true, force: true }); });
	const raw: any[] = []; const usage: any[] = [];
	const h = harness(t, (command, proc) => {
		acknowledge(command, proc);
		if (command.type !== "prompt") return;
		proc.write(message(command.message, "aborted"));
		proc.write({ type: "tool_execution_end", toolName: "report_stage", result: { details: { stage_id: command.message } } });
		proc.write({ type: "agent_end", messages: [message(command.message).message] });
		proc.write({ type: "agent_settled" });
	});
	const child = createPersistentChild(profile);
	const first = await child.run(request("stage-one", { onUsage: (value) => usage.push(value), onEvent: (event) => raw.push(event) }), context);
	const second = await child.run(request("stage-two", { onUsage: (value) => usage.push(value) }), context);
	await child.close();
	assert.equal(h.invocations.length, 1);
	assert.equal(first.failed, false); assert.equal(first.text, "stage-one");
	assert.equal(second.text, "stage-two");
	assert.equal((first.details as any).agent_id, (second.details as any).agent_id);
	assert.equal((second.details as any).messages.length, 1);
	assert.equal(usage.length, 2);
	assert.ok(raw.some((event) => event.type === "tool_execution_end"));
	assert.deepEqual(h.commands.filter((command) => command.type === "set_auto_compaction").map((command) => command.enabled), [true]);
	const invocation = h.invocations[0];
	assert.match(invocation.args[0], /pi-coding-agent\/dist\/cli\.js$/);
	assert.equal(invocation.args[invocation.args.indexOf("--mode") + 1], "rpc");
	assert.ok(invocation.args.includes("--no-session")); assert.ok(invocation.args.includes("--no-builtin-tools"));
	assert.ok(invocation.args.includes("/fixture/executor.ts")); assert.ok(invocation.args.includes("/fixture/mcp.ts"));
	assert.equal(invocation.args[invocation.args.indexOf("--model") + 1], "local/fixture");
	assert.equal(invocation.args[invocation.args.indexOf("--thinking") + 1], "medium");
	assert.equal(invocation.options.env.AGBENCH_SUBAGENT_EVENT_FD, undefined);
	assert.equal(invocation.options.env.PI_CHILD_TOOL_ACCESS, undefined);
	assert.equal(invocation.options.env.AGBENCH_PI_STARTUP_DEADLINE_FILE, undefined);
	assert.ok(BigInt(invocation.options.env.AGBENCH_PI_STARTUP_DEADLINE_NS) > 1n);
	assert.equal(invocation.prompt, profile.systemPrompt);
	assert.equal(fs.existsSync(invocation.args[invocation.args.indexOf("--append-system-prompt") + 1]), false);
	const frames = fs.readFileSync(target, "utf8").trim().split("\n").map((line) => JSON.parse(line));
	assert.equal(new Set(frames.map((frame) => frame.agent_id)).size, 1);
	assert.deepEqual(frames.map((frame) => frame.child_sequence), frames.map((_, index) => index + 1));
	assert.deepEqual(frames.filter((frame) => frame.event.type === "message_end").map((frame) => frame.parent_tool_call_id), ["stage-one", "stage-two"]);
	await assert.rejects(child.run(request("stage-three"), context), /closed/);
});

test("agent_end and compaction_end do not release a stage until agent_settled", async (t) => {
	let current: any; let prompted!: () => void;
	const ready = new Promise<void>((resolve) => { prompted = resolve; });
	const usage: any[] = [];
	harness(t, (command, proc) => {
		acknowledge(command, proc);
		if (command.type !== "prompt") return;
		current = proc; proc.write(message("ready")); proc.write({ type: "agent_end", messages: [] });
		proc.write({ type: "compaction_start", reason: "threshold" });
		proc.write({ type: "compaction_end", reason: "threshold", result: { usage: { input: 3, output: 1 } } });
		prompted();
	});
	const child = createPersistentChild(profile);
	let finished = false;
	const result = child.run(request("one", { onUsage: (value) => usage.push(value) }), context).then((value) => { finished = true; return value; });
	await ready; await tick(); assert.equal(finished, false);
	current.write({ type: "agent_settled" });
	assert.equal((await result).text, "ready"); assert.equal(usage.length, 2);
	await child.close();
});

test("external abort first cancels RPC,waits for exit,and permanently prevents replacement sessions", async (t) => {
	let prompted!: () => void;
	const ready = new Promise<void>((resolve) => { prompted = resolve; });
	const h = harness(t, (command, proc) => {
		acknowledge(command, proc);
		if (command.type === "prompt") prompted();
		if (command.type === "abort") proc.write({ type: "agent_settled" });
	});
	const controller = new AbortController(); const child = createPersistentChild(profile);
	const result = child.run(request("one", { signal: controller.signal }), context);
	await ready;
	await assert.rejects(child.run(request("overlap"), context), /one active stage/);
	controller.abort();
	await assert.rejects(result, /aborted/);
	assert.ok(h.commands.some((command) => command.type === "abort"));
	assert.equal(h.processes[0].exitCode, 0); assert.deepEqual(h.signals, []);
	await assert.rejects(child.run(request("again"), context), /aborted/);
	assert.equal(h.invocations.length, 1); await child.close();
});

test("unresponsive startup and shutdown escalate SIGTERM to SIGKILL even when killed is true", async (t) => {
	const h = harness(t, () => {}, { ignoreEnd: true, ignoreSignals: true });
	const child = createPersistentChild({ ...profile, startupTimeoutMs: 10 });
	await assert.rejects(child.run(request("one"), context), /get_state timed out/);
	assert.deepEqual(h.signals, ["SIGTERM", "SIGKILL"]);
	assert.equal(h.processes[0].signalCode, "SIGKILL");
	await assert.rejects(child.run(request("again"), context), /timed out/);
	assert.equal(h.invocations.length, 1);
});

for (const corruption of ["json", "response", "extension", "callback", "prompt_failure"] as const) {
	test(`protocol or callback failure closes session: ${corruption}`, async (t) => {
		const h = harness(t, (command, proc) => {
			if (command.type !== "prompt") { acknowledge(command, proc); return; }
			if (corruption === "json") proc.stdout.write("not-json\n");
			else if (corruption === "response") proc.write({ type: "response", id: command.id, command: "new_session", success: true });
			else if (corruption === "extension") proc.write({ type: "extension_error", error: "broken extension" });
			else if (corruption === "prompt_failure") proc.write({ type: "response", id: command.id, command: "prompt", success: false, error: "unknown model" });
			else { acknowledge(command, proc); proc.write(message("callback")); }
		});
		const child = createPersistentChild(profile);
		await assert.rejects(child.run(request("one", { onEvent() { if (corruption === "callback") throw new Error("invalid report"); } }), context));
		assert.equal(h.processes[0].exitCode, 0);
		await assert.rejects(child.run(request("again"), context));
		assert.equal(h.invocations.length, 1);
	});
}

test("unexpected child exit rejects active stage and forbids silent respawn", async (t) => {
	const h = harness(t, (command, proc) => {
		acknowledge(command, proc);
		if (command.type === "prompt") proc.end(23);
	});
	const child = createPersistentChild(profile);
	await assert.rejects(child.run(request("one"), context), /exited unexpectedly/);
	await assert.rejects(child.run(request("again"), context), /exited unexpectedly/);
	assert.equal(h.invocations.length, 1);
});

test("profile mismatch and already aborted request cannot start a child", async (t) => {
	const h = harness(t, acknowledge);
	const child = createPersistentChild(profile);
	await assert.rejects(child.run(request("one", { role: "planner" }), context), /mismatch/);
	await assert.rejects(child.run(request("one", { signal: AbortSignal.abort() }), context), /aborted/);
	assert.equal(h.invocations.length, 0);
	assert.throws(() => createPersistentChild({ ...profile, startupTimeoutMs: 0 }), /timeout/);
});


test("close during an active stage waits for child exit and is idempotent", async (t) => {
    let prompted!: () => void;
    const ready = new Promise<void>((resolve) => { prompted = resolve; });
    const h = harness(t, (command, proc) => {
        acknowledge(command, proc);
        if (command.type === "prompt") prompted();
        if (command.type === "abort") proc.write({ type: "agent_settled" });
    });
    const child = createPersistentChild(profile);
    const outcome = child.run(request("one"), context);
    const failure = assert.rejects(outcome, /closed/);
    await ready;
    const closing = child.close();
    assert.equal(child.close(), closing);
    await closing; await failure;
    assert.equal(h.processes[0].exitCode, 0);
    assert.equal(h.commands.filter((command) => command.type === "abort").length, 1);
});
