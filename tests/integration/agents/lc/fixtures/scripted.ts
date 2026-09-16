import { appendFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import { createRequire } from "node:module";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { Type } from "../../../../../runtime/pi/node_modules/typebox/build/index.mjs";
import { createAssistantMessageEventStream } from "../../../../../runtime/pi/node_modules/@earendil-works/pi-ai/dist/index.js";
import { registerLocalCloud } from "../../../../../agents/lc/controller.ts";
import { createPersistentChild } from "../../../../../runtime/pi/persistent-child.ts";
import registerCloudSpecialist from "../../../../../agents/lc/specialist.ts";
import { publishHelpArtifacts } from "../../../../../agents/lc/artifacts.ts";
import { loadMcpRuntimeConfigFromEnvironment } from "../../../../../runtime/pi/mcp-adapter/src/node-config.ts";

/** Exercise real Pi and task MCP processes with deterministic, offline role responses. */
export default async function scripted(pi: any, role: "local" | "cloud" = "cloud"): Promise<void> {
    const root = fileURLToPath(new URL("../../../../../", import.meta.url));
    const sdk = createRequire(join(root, "agents/lc/mcp/package.json"));
    const { Client } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/index.js")).href);
    const { StdioClientTransport } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/stdio.js")).href);
    const script = JSON.parse(readFileSync(process.env[role === "local" ? "AGBENCH_LC_TEST_LOCAL_SCRIPT" : "AGBENCH_LC_TEST_SCRIPT"]!, "utf8"));
    const workspaces = JSON.parse(process.env.AGBENCH_LC_TEST_WORKSPACES!);
    const trace = (event: unknown) => appendFileSync(process.env.AGBENCH_LC_TEST_TRACE!, `${JSON.stringify(event)}\n`);
    const clients = new Map<string, any>();
    async function connect(node: string) {
        const client = new Client({ name: "lc-integration", version: "0.1.0" });
        await client.connect(new StdioClientTransport({
            command: process.execPath, args: [join(root, "agents/lc/mcp/server.mjs")],
            env: { ...process.env, AGBENCH_WORKSPACE_ROOT: workspaces[node], TMPDIR: process.env.AGBENCH_LC_TEST_ARTIFACT_ROOT! }, stderr: "inherit",
        }));
        return { client };
    }
    for (const node of Object.keys(workspaces)) clients.set(node, (await connect(node)).client);
    pi.on("session_shutdown", async () => { await Promise.all([...clients.values()].map(client => client.close())); });
    let calls = 0;
    const compactContext = role === "local" && process.env.AGBENCH_LC_TEST_COMPACT_CONTEXT === "1";
    pi.registerProvider(role, {
        baseUrl: "http://127.0.0.1:1/never-used", apiKey: "fixture", api: "lc-scripted",
        models: [{ id: "lc-scripted", name: `LC scripted ${role} fixture`, reasoning: false, input: ["text"],
            cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: compactContext ? 8192 : 65536, maxTokens: compactContext ? 2048 : 8192 }],
        streamSimple(model: any, context: any, options: any = {}) {
            const summarizing = !context.tools?.length;
            if (!options.signal?.aborted) trace({ type: "request", time: Date.now(), role, kind: summarizing ? "compaction" : "assistant", pid: process.pid, ordinal: calls,
                tools: (context.tools ?? []).map((tool: any) => tool.name), messages: context.messages });
            const step = options.signal?.aborted ? { content: [], stopReason: "aborted", errorMessage: "Provider request canceled before admission", usage: { input: 0, output: 0, cacheRead: 0, totalTokens: 0 } } : summarizing && compactContext
                ? process.env.AGBENCH_LC_TEST_COMPACTION_FAIL === "1"
                    ? { content: [], stopReason: "error", errorMessage: "400 scripted compaction failure" }
                    : { content: [{ type: "text", text: "COMPACTED_CONTEXT_SENTINEL: Two task inputs were inspected. Apply the Cloud review and check the output." }], stopReason: "stop" }
                : script[calls++];
            const stream = createAssistantMessageEventStream();
            const message: any = {
                role: "assistant", api: model.api, provider: model.provider, model: model.id, timestamp: Date.now(),
                content: step?.content ?? [], stopReason: step?.stopReason ?? (step ? "toolUse" : "error"),
                usage: { input: 10, output: 3, cacheRead: 2, cacheWrite: 0, totalTokens: 15,
                    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 }, ...step?.usage },
                ...(step?.errorMessage ? { errorMessage: step.errorMessage } : {}),
                ...(!step ? { errorMessage: `Unexpected extra ${role} request after scripted completion` } : {}),
            };
            void (async () => {
                try {
                    if (summarizing && compactContext) {
                        writeFileSync(`${process.env.AGBENCH_LC_TEST_TRACE}.compaction-started`, "started");
                        if (process.env.AGBENCH_LC_TEST_OVERLAP === "cloud_first") {
                            for (let i = 0; i < 400 && !existsSync(`${process.env.AGBENCH_LC_TEST_TRACE}.cloud-finished`); i++) await delay(25, undefined, { signal: options.signal });
                            if (!existsSync(`${process.env.AGBENCH_LC_TEST_TRACE}.cloud-finished`)) throw new Error("Cloud did not overlap compaction");
                        }
                    }
                    if (role === "cloud" && step?.waitForCompaction) {
                        for (let i = 0; i < 400 && !existsSync(`${process.env.AGBENCH_LC_TEST_TRACE}.compaction-started`); i++) await delay(25, undefined, { signal: options.signal });
                        if (!existsSync(`${process.env.AGBENCH_LC_TEST_TRACE}.compaction-started`)) throw new Error("Compaction did not start while Cloud was pending");
                        if (process.env.AGBENCH_LC_TEST_OVERLAP === "compaction_first") await delay(100, undefined, { signal: options.signal });
                        writeFileSync(`${process.env.AGBENCH_LC_TEST_TRACE}.cloud-finished`, "finished");
                    }
                    options.signal?.throwIfAborted();
                } catch (error) {
                    message.stopReason = options.signal?.aborted ? "aborted" : "error";
                    message.errorMessage = String(error);
                }
                trace({ type: "response", role, kind: summarizing ? "compaction" : "assistant", time: Date.now(), pid: process.pid, stopReason: message.stopReason });
                if (["error", "aborted"].includes(message.stopReason)) stream.push({ type: "error", reason: message.stopReason, error: message });
                else stream.push({ type: "done", reason: message.stopReason, message });
                stream.end();
            })();
            return stream;
        },
    });
    async function call(node: string, name: string, args: object, signal?: AbortSignal) {
        const result = await clients.get(node).callTool({ name, arguments: args }, undefined, { signal, timeout: 15000 });
        if (result.isError) throw new Error(result.content.map((block: any) => block.text ?? "").join("\n"));
        return result;
    }
    const inventory = (await clients.values().next().value.listTools()).tools;
    for (const definition of inventory) {
        pi.registerTool({
            name: definition.name, label: definition.name, description: definition.description,
            parameters: { ...definition.inputSchema, properties: { ...definition.inputSchema.properties, node: Type.String() },
                required: [...(definition.inputSchema.required ?? []), "node"] },
            async execute(_id: string, args: any, signal?: AbortSignal) {
                trace({ type: "tool", role, pid: process.pid, name: definition.name, args });
                if (definition.name === "read" && args.path.endsWith("/wait-for-abort")) {
                    writeFileSync(`${args.path}.started`, String(process.pid));
                    await new Promise<void>((resolve, reject) => {
                        const timer = setTimeout(() => { writeFileSync(`${args.path}.completed`, "unexpected completion"); resolve(); }, 10000);
                        const abort = () => { clearTimeout(timer); writeFileSync(`${args.path}.aborted`, "aborted"); reject(new Error("Fixture read aborted")); };
                        if (signal?.aborted) abort(); else signal?.addEventListener("abort", abort, { once: true });
                    });
                }
                const { node, ...parameters } = args;
                const result = await call(node, definition.name, parameters, signal);
                return { content: result.content, details: { node } };
            },
        });
    }
    if (role === "local") {
        const prompt = (name: string) => readFileSync(join(root, `agents/lc/prompts/${name}.md`), "utf8");
        registerLocalCloud(pi, () => createPersistentChild({
            policyId: "lc-integration", role: "specialist", systemPrompt: `${prompt("specialist")}\n\n${prompt("child")}`,
            extensions: [join(root, "tests/integration/agents/lc/fixtures/scripted.ts")],
            startupTimeoutMs: 15000, shutdownTimeoutMs: 500,
        }), prompt("parent"), process.env, async (params: any, signal?: AbortSignal) => {
            const { node, ...args } = params;
            trace({ type: "check", role, pid: process.pid, node, args });
            const result = await clients.get(node).callTool({ name: "bash", arguments: args }, undefined, { signal, timeout: 15000 });
            return { status: result.isError ? "failed" : "passed", node, command: args.command,
                output: result.content.map((block: any) => block.text ?? "").join("\n") };
        });
        return;
    }
    for (const name of ["consult_cloud", "execute_local", "subagent"]) {
        pi.registerTool({ name, label: name, description: "Forbidden fixture delegation", parameters: Type.Object({}),
            async execute() { trace({ type: "forbidden", name }); throw new Error("Forbidden delegation executed"); } });
    }
    registerCloudSpecialist(pi, new Set(Object.keys(workspaces)), async (files, signal) => {
        if (files.length) trace({ type: "publish", pid: process.pid, names: files.map(file => file.name) });
        return publishHelpArtifacts(files, signal, {
            loadConfig: loadMcpRuntimeConfigFromEnvironment,
            connect: (_gateway, node) => connect(node.id),
        });
    });
}
