import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { publishHelpArtifacts, type ArtifactPublisherDependencies } from "../../../../../agents/lc/artifacts.ts";

const config = { tools: ["read", "publish_help_artifacts"], gateway: { transport: "unix" as const, socket: "/tmp/gateway.sock", token: "test-token" },
    nodes: [{ id: "one", description: "First node" }, { id: "two", description: "Second node" }] };
const file = (node = "one", name = "fix.patch", content = "--- old\n+++ new\n") => ({ node, name, content });
const receipt = ({ name, content }: { name: string; content: string }) => ({ name, path: `/tmp/help/batch/${name}`,
    bytes: Buffer.byteLength(content), sha256: createHash("sha256").update(content).digest("hex") });
const response = (artifacts: unknown[]) => ({ content: [{ type: "text", text: JSON.stringify({ artifacts }) }] });

function fixture(result?: (files: any[], node: string, options: any) => unknown) {
    const calls: { node: string; request: any; options: any }[] = [];
    const connects: string[] = [];
    const closes: string[] = [];
    const boundary: ArtifactPublisherDependencies = {
        loadConfig: () => config,
        connect: async (gateway, node, deadline) => {
            assert.equal(gateway, config.gateway);
            const remainingMs = Number(deadline - process.hrtime.bigint()) / 1e6;
            assert.ok(remainingMs > 0 && remainingMs <= 15_000);
            connects.push(node.id);
            return { client: {
                callTool: async (request, schema, options) => {
                    assert.equal(schema, undefined);
                    calls.push({ node: node.id, request, options });
                    return result ? result(request.arguments.files, node.id, options) : response(request.arguments.files.map(receipt).reverse());
                },
                close: async () => { closes.push(node.id); },
            } };
        },
    };
    return { boundary, calls, connects, closes };
}

test("artifact publication groups node batches, preserves UTF-8 bytes, and returns input order", async () => {
    const f = fixture();
    const files = [file("two", "same.txt", "caf\u00e9\n"), file("one", "same.txt", "line\r\n"), file("two", "empty.txt", "")];
    const signal = new AbortController().signal;
    const result = await publishHelpArtifacts(files, signal, f.boundary);
    assert.deepEqual(result, files.map(item => ({ node: item.node, ...receipt(item) })));
    assert.deepEqual(f.connects, ["two", "one"]);
    assert.deepEqual(f.closes, ["two", "one"]);
    assert.deepEqual(f.calls.map(call => call.request), [
        { name: "publish_help_artifacts", arguments: { files: files.filter(item => item.node === "two").map(({ name, content }) => ({ name, content })) } },
        { name: "publish_help_artifacts", arguments: { files: files.filter(item => item.node === "one").map(({ name, content }) => ({ name, content })) } },
    ]);
    for (const call of f.calls) { assert.equal(call.options.signal, signal); assert.equal(call.options.timeout, 60_000); }
});

test("empty submissions and pre-admission cancellation open no connection", async () => {
    const boundary = { loadConfig: () => { throw new Error("No configuration expected"); } } as any;
    assert.deepEqual(await publishHelpArtifacts([], undefined, boundary), []);
    const abort = new AbortController();
    abort.abort(new Error("Canceled before admission"));
    await assert.rejects(publishHelpArtifacts([], abort.signal, boundary), /Canceled before admission/);
});

test("invalid node, duplicate filename, and missing publisher contract fail before effects", async () => {
    const f = fixture();
    await assert.rejects(publishHelpArtifacts([file("unknown")], undefined, f.boundary), /Unknown task node/);
    await assert.rejects(publishHelpArtifacts([file(), file()], undefined, f.boundary), /Duplicate artifact/);
    await assert.rejects(publishHelpArtifacts([file()], undefined, { ...f.boundary, loadConfig: () => ({ ...config, tools: ["read"] }) }), /missing publish_help_artifacts/);
    assert.deepEqual(f.connects, []);
});

test("malformed, incomplete, redirected, or content-mismatched receipts cannot report success", async () => {
    const valid = receipt(file());
    const variants = [
        null, { isError: true, content: [] }, { content: [] },
        { content: [{ type: "text", text: "not JSON" }] }, response([]),
        response([{ ...valid, extra: true }]), response([{ ...valid, name: "unknown.txt" }]),
        ...["relative/fix.patch", "/tests/fix.patch", "/tmp/../fix.patch", "/tmp/./fix.patch", "/tmp/other.txt", "/tmp/help/fi\u0000x.patch"].map(path => response([{ ...valid, path }])),
        response([{ ...valid, bytes: valid.bytes + 1 }]), response([{ ...valid, sha256: "0".repeat(64) }]),
    ];
    for (const variant of variants) {
        const f = fixture(() => variant);
        await assert.rejects(publishHelpArtifacts([file()], undefined, f.boundary));
        assert.deepEqual(f.closes, ["one"]);
    }
    const duplicate = fixture(files => response([receipt(files[0]), receipt(files[0])]));
    await assert.rejects(publishHelpArtifacts([file(), file("one", "other.txt")], undefined, duplicate.boundary), /duplicate filename/);
    assert.deepEqual(duplicate.closes, ["one"]);
});

test("MCP failure closes its client and prevents publication on later nodes", async () => {
    const f = fixture(() => { throw new Error("Gateway request failed"); });
    await assert.rejects(publishHelpArtifacts([file("one"), file("two")], undefined, f.boundary), /Gateway request failed/);
    assert.deepEqual(f.connects, ["one"]);
    assert.deepEqual(f.closes, ["one"]);
});

test("request cancellation is propagated and closes the initialized client", async () => {
    const controller = new AbortController();
    const f = fixture((files, _node, options) => {
        assert.equal(options.signal, controller.signal);
        controller.abort(new Error("Publication canceled"));
        return response(files.map(receipt));
    });
    await assert.rejects(publishHelpArtifacts([file()], controller.signal, f.boundary), /Publication canceled/);
    assert.deepEqual(f.closes, ["one"]);
});

test("canceling initialization returns promptly and closes a connection that arrives later", async () => {
    let deliver!: (connection: any) => void;
    let closed = false;
    const controller = new AbortController();
    const boundary: ArtifactPublisherDependencies = {
        loadConfig: () => config,
        connect: () => new Promise(resolve => { deliver = resolve; }),
    };
    const pending = publishHelpArtifacts([file()], controller.signal, boundary);
    controller.abort(new Error("Initialization canceled"));
    await assert.rejects(pending, /Initialization canceled/);
    deliver({ client: { close: async () => { closed = true; }, callTool: async () => { throw new Error("Must not publish after cancellation"); } } });
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(closed, true);
});
