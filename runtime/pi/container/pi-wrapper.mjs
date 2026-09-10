/** Runner-controlled Pi process wrapper for container FD multiplexing. */

import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { constants as osConstants } from "node:os";
import { createInterface } from "node:readline";

const separator = process.argv.indexOf("--", 2);
if (separator < 0 || separator === process.argv.length - 1) {
	process.stderr.write("pi-wrapper: missing command after --\n");
	process.exit(64);
}

const command = process.argv[separator + 1];
const args = process.argv.slice(separator + 2);
let pendingWrite = Promise.resolve();

function writeFrame(frame) {
	const line = `${JSON.stringify({
		schema_version: 1,
		kind: "agbench.pi_wrapper",
		...frame,
	})}\n`;

	pendingWrite = pendingWrite.then(
		() => new Promise((resolve, reject) => {
			process.stderr.write(line, "utf8", (error) => {
				if (error) reject(error);
				else resolve();
			});
		}),
	);
	return pendingWrite;
}

const childEnvironment = { ...process.env, AGBENCH_SUBAGENT_EVENT_FD: "3" };
const deadlineFile = childEnvironment.AGBENCH_PI_STARTUP_DEADLINE_FILE;
if (deadlineFile) {
	const deadline = JSON.parse(readFileSync(deadlineFile, "utf8"));
	childEnvironment.AGBENCH_PI_STARTUP_DEADLINE_NS = deadline.deadline_monotonic_ns;
}
delete childEnvironment.AGBENCH_PI_STARTUP_DEADLINE_FILE;

const child = spawn(command, args, {
	env: childEnvironment,
	stdio: ["inherit", "inherit", "pipe", "pipe"],
});

const childStderr = createInterface({
	input: child.stderr,
	crlfDelay: Infinity,
});
childStderr.on("line", (text) => {
	void writeFrame({ channel: "stderr", text });
});

const subagentStream = child.stdio[3];
const subagentLines = createInterface({
	input: subagentStream,
	crlfDelay: Infinity,
});
subagentLines.on("line", (record) => {
	void writeFrame({ channel: "subagent_event", record });
});

for (const signal of ["SIGINT", "SIGTERM"]) {
	process.on(signal, () => {
		if (!child.killed) child.kill(signal);
	});
}

child.on("error", (error) => {
	void writeFrame({
		channel: "stderr",
		text: `pi-wrapper: ${error.message}`,
	});
});

child.on("close", async (code, signal) => {
	await pendingWrite;

	if (signal) {
		process.exitCode = 128 + (osConstants.signals[signal] ?? 0);
		return;
	}
	process.exitCode = code ?? 1;
});
