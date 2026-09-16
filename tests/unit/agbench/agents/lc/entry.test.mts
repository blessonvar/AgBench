import assert from "node:assert/strict";
import childProcess from "node:child_process";
import { EventEmitter } from "node:events";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { syncBuiltinESMExports } from "node:module";
import { PassThrough } from "node:stream";
import test from "node:test";
import extension from "../../../../../agents/lc/extension.ts";
import { HELP_REPORT_TYPE } from "../../../../../agents/lc/contract.ts";

const request = { question: "Which parser fix should I apply?" };
const report = { status: "needs_evidence", summary: "Run the parser fixture", artifacts: [], evidence: [], next_actions: ["Capture parser output"], unresolved: [] };

test("LC entry lazily launches Flash RPC with its own Cloud permissions, MCP, thinking, and issue context", async t => {
    const directory = mkdtempSync(join(tmpdir(), "agbench-lc-entry-"));
    const config = join(directory, "nodes.json");
    writeFileSync(config, JSON.stringify({ schema_version: 2, tools: ["read", "publish_help_artifacts"],
        gateway: { transport: "unix", socket: "/fixture/socket", token: "fixture" }, nodes: [{ id: "task", description: "Fixture node" }] }));
    const previous = { ...process.env };
    Object.assign(process.env, { PI_SUBAGENT_MODEL: "deepseek/deepseek-v4-flash", PI_SUBAGENT_THINKING: "high",
        AGBENCH_MCP_EXTENSION_FILE: "/fixture/mcp.ts", AGBENCH_MCP_NODES_FILE: config });
    delete process.env.AGBENCH_SUBAGENT_EVENT_FD;
    const invocations: any[] = [], commands: any[] = [];
    const spawn = t.mock.method(childProcess, "spawn", ((_command: string, args: string[], options: any) => {
        invocations.push({ args, options, prompt: readFileSync(args[args.indexOf("--append-system-prompt") + 1], "utf8") });
        const proc = Object.assign(new EventEmitter(), {
            stdout: new PassThrough(), stderr: new PassThrough(), stdin: new PassThrough(), pid: 234,
            write(event: any) { this.stdout.write(`${JSON.stringify(event)}\n`); },
            kill() { this.emit("close", 0); return true; },
        });
        proc.stdin.on("data", (data: Buffer) => {
            for (const line of data.toString().trim().split("\n")) {
                const command = JSON.parse(line); commands.push(command);
                queueMicrotask(() => {
                    proc.write({ id: command.id, type: "response", command: command.type, success: true });
                    if (command.type !== "prompt") return;
                    proc.write({ type: "message_end", message: { role: "assistant", provider: "deepseek", content: [], stopReason: "toolUse", usage: { input: 4, output: 2, cacheRead: 1 } } });
                    proc.write({ type: "tool_execution_end", toolName: "submit_help", isError: false, result: { details: { type: HELP_REPORT_TYPE, schema_version: 1, report } } });
                    proc.write({ type: "agent_settled" });
                });
            }
        });
        proc.stdin.on("finish", () => proc.emit("close", 0));
        return proc;
    }) as any);
    syncBuiltinESMExports();
    const hooks = new Map<string, Function[]>(); const registered: string[] = []; let tool: any;
    extension({ on(name: string, fn: Function) { hooks.set(name, [...(hooks.get(name) ?? []), fn]); }, registerTool(value: any) { registered.push(value.name); if (value.name === "consult_cloud") tool = value; }, setActiveTools() {} } as any);
    t.after(async () => {
        try { for (const hook of hooks.get("session_shutdown") ?? []) await hook(); }
        finally { spawn.mock.restore(); syncBuiltinESMExports(); process.env = previous; rmSync(directory, { recursive: true, force: true }); }
    });
    assert.equal(invocations.length, 0);
    assert.deepEqual(new Set(registered), new Set(["consult_cloud", "run_check", "report_check"]));
    const context = { cwd: directory, abort() {} };
    const first = await tool.execute("first", request, undefined, undefined, context);
    assert.equal(first.isError, false, first.content[0].text); assert.equal(first.details.organization.cloudTokens, 7);
    assert.equal(first.details.organization.consultationPolicy, "review-v7");
    const second = await tool.execute("second", { ...request, follow_up: { issue_id: first.details.issue_id, previous_consultation: first.details.consultation_id } }, undefined, undefined, context);
    assert.equal(second.isError, false); assert.equal(invocations.length, 1); assert.equal(second.details.organization.cloudTokens, 14);
    const invocation = invocations[0];
    assert.equal(invocation.args[invocation.args.indexOf("--mode") + 1], "rpc");
    assert.equal(invocation.args[invocation.args.indexOf("--model") + 1], "deepseek/deepseek-v4-flash");
    assert.equal(invocation.args[invocation.args.indexOf("--thinking") + 1], "high");
    assert.ok(invocation.args.includes("--no-session")); assert.ok(invocation.args.includes("--no-builtin-tools"));
    assert.ok(invocation.args.includes("/fixture/mcp.ts"));
    assert.ok(invocation.args.some((arg: string) => arg.endsWith("agents/lc/specialist.ts")));
    assert.ok(!invocation.args.some((arg: string) => arg.endsWith("agents/cl/executor.ts") || arg.endsWith("read-only.ts") || arg.endsWith("agents/lc/extension.ts")));
    assert.equal(invocation.options.env.AGBENCH_MCP_NODES_FILE, config);
    assert.equal(invocation.options.env.AGBENCH_SUBAGENT_EVENT_FD, undefined);
    assert.match(invocation.prompt, /submit_help/);
    assert.equal(commands.filter(command => command.type === "prompt").length, 2);
});
