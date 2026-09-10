import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { Type } from "../../../../../runtime/pi/node_modules/typebox/build/index.mjs";
import { createAssistantMessageEventStream } from "../../../../../runtime/pi/node_modules/@earendil-works/pi-ai/dist/index.js";
import registerCloudSpecialist from "../../../../../agents/lc/specialist.ts";
import { publishHelpArtifacts } from "../../../../../agents/lc/artifacts.ts";
import { loadMcpRuntimeConfigFromEnvironment } from "../../../../../runtime/pi/mcp-adapter/src/node-config.ts";

/** Exercise real Pi and task MCP processes with deterministic, offline Cloud responses. */
export default async function scripted(pi: any): Promise<void> {
    const root = fileURLToPath(new URL("../../../../../", import.meta.url));
    const sdk = createRequire(join(root, "agents/lc/mcp/package.json"));
    const { Client } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/index.js")).href);
    const { StdioClientTransport } = await import(pathToFileURL(sdk.resolve("@modelcontextprotocol/sdk/client/stdio.js")).href);
    const script = JSON.parse(readFileSync(process.env.AGBENCH_LC_TEST_SCRIPT!, "utf8"));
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
    pi.registerProvider("cloud", {
        baseUrl: "http://127.0.0.1:1/never-used", apiKey: "fixture", api: "lc-scripted",
        models: [{ id: "lc-scripted", name: "LC scripted Cloud fixture", reasoning: false, input: ["text"],
            cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 65536, maxTokens: 8192 }],
        streamSimple(model: any, context: any) {
            trace({ type: "request", pid: process.pid, ordinal: calls, tools: context.tools.map((tool: any) => tool.name), messages: context.messages });
            const step = script[calls++];
            const stream = createAssistantMessageEventStream();
            const message: any = {
                role: "assistant", api: model.api, provider: model.provider, model: model.id, timestamp: Date.now(),
                content: step?.content ?? [], stopReason: step?.stopReason ?? (step ? "toolUse" : "error"),
                usage: { input: 10, output: 3, cacheRead: 2, cacheWrite: 0, totalTokens: 15,
                    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } },
                ...(!step ? { errorMessage: "Unexpected extra Cloud request after scripted handoff" } : {}),
            };
            if (step) stream.push({ type: "done", reason: message.stopReason, message });
            else stream.push({ type: "error", reason: "error", error: message });
            stream.end();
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
                trace({ type: "tool", pid: process.pid, name: definition.name, args });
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
