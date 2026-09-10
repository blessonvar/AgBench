import test from "node:test";
import assert from "node:assert/strict";
import register from "../../../../../runtime/pi/extensions/local.ts";

function withEnvironment(values: Record<string, string>, run: () => void) {
    const before = { ...process.env };
    try { Object.assign(process.env, values); run(); }
    finally { for (const key of Object.keys(process.env)) delete process.env[key]; Object.assign(process.env, before); }
}

test("custom model metadata and non-Qwen compatibility reach provider registration", () => {
    withEnvironment({ PI_LOCAL_MODEL_ID: "custom-model", PI_LOCAL_CONTEXT_WINDOW: "32768",
        PI_LOCAL_MAX_TOKENS: "2048", PI_LOCAL_REASONING: "false", PI_LOCAL_COMPAT: "{}" }, () => {
        let result: any;
        register({ registerProvider: (_name: string, config: any) => { result = config; } } as any);
        assert.equal(result.models[0].id, "custom-model");
        assert.equal(result.models[0].reasoning, false);
        assert.equal(result.models[0].contextWindow, 32768);
        assert.equal(result.models[0].maxTokens, 2048);
        assert.deepEqual(result.models[0].compat, {});
    });
});

test("invalid limits and reasoning fail before registration", () => {
    for (const values of [{ PI_LOCAL_CONTEXT_WINDOW: "0" }, { PI_LOCAL_REASONING: "maybe" },
        { PI_LOCAL_CONTEXT_WINDOW: "10", PI_LOCAL_MAX_TOKENS: "20" }]) {
        withEnvironment(values as Record<string, string>, () => {
            assert.throws(() => register({ registerProvider: () => assert.fail("must not register") } as any));
        });
    }
});
