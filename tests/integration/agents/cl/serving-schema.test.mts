import assert from "node:assert/strict";
import test from "node:test";
import { StageReportParameters } from "../../../../agents/cl/contract.ts";

const endpoint = process.env.AGBENCH_TEST_LLAMA_BASE_URL;
const model = process.env.AGBENCH_TEST_LLAMA_MODEL;

test("local serving compiles the CL report_stage tool grammar", { skip: !endpoint || !model }, async () => {
    const response = await fetch(`${endpoint!.replace(/\/$/, "")}/chat/completions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(120_000),
        body: JSON.stringify({
            model,
            messages: [{ role: "user", content: "Report a completed stage with summary OK and empty lists." }],
            tools: [{ type: "function", function: { name: "report_stage", description: "Report stage results.", parameters: StageReportParameters } }],
            max_tokens: 1,
            stream: false,
        }),
    });
    const body = await response.text();
    assert.equal(response.status, 200, body);
    assert.ok(Array.isArray(JSON.parse(body).choices));
});
