import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

/** Register the local OpenAI-compatible model from injected configuration; reject invalid settings at startup. */
export default function registerLocalQwen(pi: ExtensionAPI): void {
    const positiveInteger = (name: string, fallback: number): number => {
        const value = Number(process.env[name] ?? fallback);
        if (!Number.isSafeInteger(value) || value <= 0) throw new Error(`Invalid ${name}`);
        return value;
    };
    const id = process.env.PI_LOCAL_MODEL_ID ?? "Qwen3.8-27B-UD-Q6_K_L";
    if (!id.trim()) throw new Error("PI_LOCAL_MODEL_ID must not be empty");
    const reasoning = process.env.PI_LOCAL_REASONING ?? "true";
    if (!["true", "false"].includes(reasoning)) throw new Error("Invalid PI_LOCAL_REASONING");
    const compat = JSON.parse(process.env.PI_LOCAL_COMPAT ??
        '{"supportsDeveloperRole":false,"supportsReasoningEffort":false,"maxTokensField":"max_tokens","thinkingFormat":"qwen-chat-template"}');
    if (!compat || Array.isArray(compat) || typeof compat !== "object") throw new Error("Invalid PI_LOCAL_COMPAT");
    const contextWindow = positiveInteger("PI_LOCAL_CONTEXT_WINDOW", 65536);
    const maxTokens = positiveInteger("PI_LOCAL_MAX_TOKENS", 8192);
    if (maxTokens > contextWindow) throw new Error("Local maxTokens exceeds contextWindow");
    pi.registerProvider("local", {
        baseUrl: process.env.PI_LOCAL_BASE_URL ?? "http://127.0.0.1:8080/v1",
        apiKey: "local",
        api: "openai-completions",
        models: [{
            id, name: id, reasoning: reasoning === "true", input: ["text"],
            cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
            contextWindow, maxTokens, compat,
        }],
    });
}
