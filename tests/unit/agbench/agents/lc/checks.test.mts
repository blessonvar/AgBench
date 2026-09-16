import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { runCheck, type RunCheckDependencies } from "../../../../../agents/lc/checks.ts";

function fixture(t: any, response: any = { content: [{ type: "text", text: "2 checks passed\n" }] }) {
    const directory = mkdtempSync(join(tmpdir(), "lc-check-"));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const configPath = join(directory, "nodes.json");
    const config = { schema_version: 2, tools: ["bash", "read"],
        gateway: { transport: "unix", socket: "/tmp/check-gateway.sock", token: "private-test-token" },
        nodes: [{ id: "one", description: "First task node" }, { id: "two", description: "Second task node" }] };
    const save = () => writeFileSync(configPath, JSON.stringify(config));
    save();
    const env = { AGBENCH_MCP_NODES_FILE: configPath };
    const connections: string[] = [];
    const requests: any[] = [];
    const closes: string[] = [];
    const boundary: RunCheckDependencies = {
        async connect(gateway, node, deadline) {
            assert.deepEqual(gateway, config.gateway);
            const remainingMs = Number(deadline - process.hrtime.bigint()) / 1e6;
            assert.ok(remainingMs > 0 && remainingMs <= 15000);
            connections.push(node.id);
            return { client: {
                async callTool(request, schema, options) {
                    assert.equal(schema, undefined);
                    requests.push({ request, options });
                    return typeof response === "function" ? response(options) : response;
                },
                async close() { closes.push(node.id); },
            } };
        },
    };
    return { env, config, save, boundary, connections, requests, closes };
}

test("run_check routes the exact command and timeout to the selected task node and closes its client", async t => {
    const f = fixture(t);
    const signal = new AbortController().signal;
    const params = { node: "two", command: "python checks.py --label '$value'\n", timeout: 1.25 };
    assert.deepEqual(await runCheck(params, signal, f.env, f.boundary), {
        status: "passed", node: "two", command: params.command, output: "2 checks passed\n",
    });
    assert.deepEqual(f.connections, ["two"]);
    assert.deepEqual(f.requests, [{ request: { name: "bash", arguments: { command: params.command, timeout: 1.25 } },
        options: { timeout: 6250, signal } }]);
    assert.deepEqual(f.closes, ["two"]);
});

test("run_check preserves failed command evidence and does not infer failure from exit-zero text", async t => {
    for (const isError of [false, true]) {
        const output = "Assertion failed: expected 3, got 2\n\nCommand exited with code 1";
        const f = fixture(t, { content: [{ type: "text", text: output }], isError });
        const result = await runCheck({ node: "one", command: "python check.py" }, undefined, f.env, f.boundary);
        assert.equal(result.status, isError ? "failed" : "passed");
        assert.equal(result.output, output);
        assert.deepEqual(f.requests[0].request.arguments, { command: "python check.py" });
        assert.equal(f.requests[0].options.timeout, 7200000);
        assert.deepEqual(f.closes, ["one"]);
        assert.doesNotMatch(JSON.stringify(result), /private-test-token|check-gateway/);
    }
});

test("invalid checks and runtime nodes are rejected before opening a connection", async t => {
    const f = fixture(t);
    for (const params of [
        { node: "unknown", command: "true" }, { node: "one", command: " " },
        { node: "one", command: "true", timeout: 0 }, { node: "one", command: "true", timeout: Number.POSITIVE_INFINITY },
        { node: "one", command: "true", timeout: 2147484 }, { node: "one", command: "true", unexpected: "field" },
    ]) await assert.rejects(runCheck(params, undefined, f.env, f.boundary));
    await assert.rejects(runCheck({ node: "one", command: "true" }, undefined, {}, f.boundary), /AGBENCH_MCP_NODES_FILE/);
    f.config.tools = ["read"];
    f.save();
    await assert.rejects(runCheck({ node: "one", command: "true" }, undefined, f.env, f.boundary), /missing bash/);
    assert.deepEqual(f.connections, []);
});

test("transport failures and malformed responses cannot become completed checks and still close the client", async t => {
    for (const response of [
        () => { throw new Error("Gateway disconnected"); }, null, { toolResult: "incomplete asynchronous result" },
        { content: [{ type: "text", text: 17 }] }, { content: [], isError: "false" },
    ]) {
        const f = fixture(t, response);
        await assert.rejects(runCheck({ node: "one", command: "true" }, undefined, f.env, f.boundary));
        assert.deepEqual(f.closes, ["one"]);
    }
});

test("cancellation is forwarded and cannot return a successful check result", async t => {
    const controller = new AbortController();
    const f = fixture(t, (options: any) => {
        assert.equal(options.signal, controller.signal);
        controller.abort(new Error("Attempt canceled"));
        return { content: [{ type: "text", text: "completed too late" }] };
    });
    await assert.rejects(runCheck({ node: "one", command: "sleep 5" }, controller.signal, f.env, f.boundary), /Attempt canceled/);
    assert.deepEqual(f.closes, ["one"]);
    await assert.rejects(runCheck({ node: "one", command: "true" }, controller.signal, f.env, f.boundary), /Attempt canceled/);
    assert.deepEqual(f.connections, ["one"]);
});

test("a connection completed after cancellation is closed without running a command", async t => {
    const f = fixture(t);
    const controller = new AbortController();
    const boundary: RunCheckDependencies = { async connect(...args) {
        const connection = await f.boundary.connect(...args);
        controller.abort(new Error("Canceled during connection"));
        return connection;
    } };
    await assert.rejects(runCheck({ node: "two", command: "true" }, controller.signal, f.env, boundary), /Canceled during connection/);
    assert.deepEqual(f.requests, []);
    assert.deepEqual(f.closes, ["two"]);
});
