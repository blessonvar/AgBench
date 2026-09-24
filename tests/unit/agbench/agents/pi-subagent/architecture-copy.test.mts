import assert from "node:assert/strict";
import test from "node:test";
import { cpSync, mkdtempSync, mkdirSync, readFileSync, writeFileSync, symlinkSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import cl from "../../../../../agents/cl/extension.ts";
import lc from "../../../../../agents/lc/extension.ts";
import { createChildRunner } from "../../../../../runtime/pi/launcher.ts";

const root = fileURLToPath(new URL("../../../../../", import.meta.url));
function register(extension: any) {
    const hooks = new Map<string, Function>();
    const tools = new Map<string, any>();
    extension({ on(name: string, fn: Function) {
        const previous = hooks.get(name);
        hooks.set(name, previous ? (...args: any[]) => { const first = previous(...args); return fn(...args) ?? first; } : fn);
    }, registerTool(value: any) {
        assert.equal(tools.has(value.name), false, `Duplicate tool: ${value.name}`);
        tools.set(value.name, value);
    } });
    return { tools, hooks };
}

test("architecture entries select their own tools without a policy registry", () => {
    assert.deepEqual([...register(cl).tools.keys()].sort(), ["execute_local"]);
    assert.deepEqual([...register(lc).tools.keys()].sort(), ["consult_cloud", "report_check", "run_check"]);
});

test("copied architecture loads its own controller and prompts without changing runtime", async () => {
    const scratch = mkdtempSync(join(tmpdir(), "agbench-architecture-"));
    try {
        const custom = join(scratch, "agents/custom");
        mkdirSync(join(scratch, "agents"));
        cpSync(join(root, "agents/cl"), custom, { recursive: true, filter: (src) => !src.includes("node_modules") });
        symlinkSync(join(root, "runtime"), join(scratch, "runtime"));
        symlinkSync(join(root, "agents/cl/node_modules"), join(custom, "node_modules"));
        const controller = join(custom, "controller.ts");
        writeFileSync(controller, readFileSync(controller, "utf8").replace('label: "Local executor"', 'label: "Custom coordinator"'));
        writeFileSync(join(custom, "prompts/parent.md"), "CUSTOM ARCHITECTURE PROMPT");
        const extension = (await import(pathToFileURL(join(custom, "extension.ts")).href)).default;
        const loaded = register(extension);
        assert.equal(loaded.tools.get("execute_local").label, "Custom coordinator");
        const prompt = loaded.hooks.get("before_agent_start")!({ systemPrompt: "base" }, { abort() {} });
        await loaded.hooks.get("agent_settled")!();
        assert.match(prompt.systemPrompt, /CUSTOM ARCHITECTURE PROMPT/);
        assert.equal(register(cl).tools.get("execute_local").label, "Local executor");
    } finally { rmSync(scratch, { recursive: true, force: true }); }
});

test("launcher rejects undeclared roles before starting any process", async () => {
    const run = createChildRunner("custom", { analyst: "custom role" }, "custom protocol");
    await assert.rejects(run({ role: "worker" } as any, {} as any), /Unknown architecture role/);
});
