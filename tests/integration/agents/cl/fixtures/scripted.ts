import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { Type } from "../../../../../runtime/pi/node_modules/typebox/build/index.mjs";
import { createAssistantMessageEventStream } from "../../../../../runtime/pi/node_modules/@earendil-works/pi-ai/dist/index.js";

/** Drive pinned Pi with fixed provider responses and real file tools without making network calls. */
export default function scripted(pi: any): void {
    const script = JSON.parse(readFileSync(process.env.AGBENCH_CL_TEST_SCRIPT!, "utf8"));
    const trace = (event: unknown) => appendFileSync(process.env.AGBENCH_CL_TEST_TRACE!, `${JSON.stringify(event)}\n`);
    let calls = 0;
    pi.registerProvider("local", {
        baseUrl: "http://127.0.0.1:1/never-used", apiKey: "fixture", api: "cl-scripted",
        models: [{ id: "cl-scripted", name: "CL scripted fixture", reasoning: false, input: ["text"],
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
                ...(!step ? { errorMessage: "Unexpected extra provider request after scripted handoff" } : {}),
            };
            if (step) stream.push({ type: "done", reason: message.stopReason, message });
            else stream.push({ type: "error", reason: "error", error: message });
            stream.end();
            return stream;
        },
    });
    const parameters = Type.Object({
        node: Type.String(), path: Type.Optional(Type.String()), content: Type.Optional(Type.String()), command: Type.Optional(Type.String()),
    });
    for (const name of ["read", "bash", "edit", "write", "grep", "find", "ls", "subagent", "execute_local"]) {
        pi.registerTool({
            name, label: name, description: `Fixture ${name}`, parameters,
            async execute(_id: string, args: any, signal?: AbortSignal) {
                trace({ type: "tool", pid: process.pid, name, args });
                if (name === "write") writeFileSync(args.path, args.content);
                if (name === "bash" && args.command === "wait-for-abort") {
                    writeFileSync(`${args.path}.started`, String(process.pid));
                    await new Promise<void>((resolve, reject) => {
                        const timer = setTimeout(() => { writeFileSync(`${args.path}.completed`, "unexpected completion"); resolve(); }, 10000);
                        const abort = () => { clearTimeout(timer); writeFileSync(`${args.path}.aborted`, "aborted"); reject(new Error("Fixture tool aborted")); };
                        if (signal?.aborted) abort();
                        else signal?.addEventListener("abort", abort, { once: true });
                    });
                }
                return { content: [{ type: "text", text: name === "read" ? readFileSync(args.path, "utf8") : "ok" }], details: { fixture: true } };
            },
        });
    }
}
