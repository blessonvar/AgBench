import assert from "node:assert/strict";
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { chmod, mkdtemp, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { createServer, type Socket } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const root = fileURLToPath(new URL("../../../../", import.meta.url));
const digest = (value: string | Buffer) => createHash("sha256").update(value).digest("hex");
function docker(args: string[]) {
    const result = spawnSync("docker", args, { encoding: "utf8", timeout: 120_000, maxBuffer: 4 * 1024 * 1024 });
    if (result.error) throw result.error;
    assert.equal(result.status, 0, result.stderr);
    return result.stdout.trim();
}
function runAgent(args: string[]): Promise<string> {
    return new Promise((resolve, reject) => {
        const process = spawn("docker", args, { stdio: ["ignore", "pipe", "pipe"] });
        let stdout = "";
        let stderr = "";
        const timeout = setTimeout(() => { process.kill("SIGKILL"); reject(new Error(`Agent fixture timed out: ${stderr}`)); }, 60_000);
        process.stdout.setEncoding("utf8").on("data", chunk => { stdout += chunk; });
        process.stderr.setEncoding("utf8").on("data", chunk => { stderr += chunk; });
        process.once("error", error => { clearTimeout(timeout); reject(error); });
        process.once("close", code => {
            clearTimeout(timeout);
            const output = `${stdout}\n${stderr}`;
            if (code === 0 && output.includes("LC_GATEWAY_RESULT ")) resolve(output);
            else reject(new Error(`Agent fixture exited ${code}: ${stderr}\n${stdout}`));
        });
    });
}

// Run inside Pi's real extension loader, then exit before model selection or inference.
const extension = `
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { publishHelpArtifacts } from "/opt/agbench/agents/lc/artifacts.ts";
import { connectMcpNode } from "/opt/agbench/runtime/pi/mcp-adapter/src/mcp-client.ts";
import { loadMcpRuntimeConfigFromEnvironment } from "/opt/agbench/runtime/pi/mcp-adapter/src/node-config.ts";
export default async function gatewayProbe() {
    assert.equal(process.cwd(), "/opt/agbench");
    const fixture = JSON.parse(readFileSync("/run/lc-gateway/fixture.json", "utf8"));
    const source = readFileSync("/opt/agbench/agents/lc/artifacts.ts");
    assert.equal(createHash("sha256").update(source).digest("hex"), fixture.source_sha256, "Rebuild the Agent image before this test");
    const artifacts = await publishHelpArtifacts(fixture.files);
    const config = loadMcpRuntimeConfigFromEnvironment();
    const reads = [];
    for (const node of config.nodes) {
        const { client } = await connectMcpNode(config.gateway, node);
        try {
            for (const artifact of artifacts.filter(value => value.node === node.id)) {
                assert.equal(existsSync(artifact.path), false, "Artifact must live in the task container");
                const result = await client.callTool({ name: "read", arguments: { path: artifact.path } });
                assert.notEqual(result.isError, true);
                reads.push({ node: node.id, name: artifact.name, content: result.content.map(block => block.text ?? "").join("") });
            }
            const original = await client.callTool({ name: "read", arguments: { path: "/workspace/output.txt" } });
            assert.equal(original.content.map(block => block.text ?? "").join(""), node.id + " original output\\n");
        } finally { await client.close(); }
    }
    await new Promise(resolve => process.stdout.write("LC_GATEWAY_RESULT " + JSON.stringify({ artifacts, reads }) + "\\n", resolve));
    process.exit(0);
}
`;

test("actual Pi default publisher routes through the gateway bridge into isolated task nodes", {
    skip: process.env.AGBENCH_LC_GATEWAY_INTEGRATION !== "1" && "Set AGBENCH_LC_GATEWAY_INTEGRATION=1 with built Agent and LC MCP images",
    timeout: 180_000,
}, async t => {
    const directory = await mkdtemp(join(tmpdir(), "agbench-lc-gateway-"));
    const containers: string[] = [];
    const sockets = new Set<Socket>();
    const processes = new Set<ChildProcess>();
    const agentName = `agbench-lc-gateway-${randomUUID()}`;
    const server = createServer();
    t.after(async () => {
        for (const socket of sockets) socket.destroy();
        for (const child of processes) { child.stdin?.destroy(); child.kill("SIGTERM"); }
        if (server.listening) await new Promise<void>(resolve => server.close(() => resolve()));
        spawnSync("docker", ["rm", "--force", agentName, ...containers], { encoding: "utf8", timeout: 30_000 });
        await rm(directory, { recursive: true, force: true });
    });
    await chmod(directory, 0o755);
    const bundleContainer = docker(["create", process.env.AGBENCH_LC_MCP_BUNDLE_IMAGE ?? "agbench/lc-mcp:dev", "/opt/agbench/mcp/bin/serve"]);
    try { docker(["cp", `${bundleContainer}:/opt/agbench/mcp`, join(directory, "bundle")]); }
    finally { docker(["rm", bundleContainer]); }
    for (const file of ["server.mjs", "publisher.mjs"]) {
        assert.equal(await readFile(join(directory, "bundle", file), "utf8"), await readFile(join(root, "agents/lc/mcp", file), "utf8"), "Rebuild the LC MCP image before this test");
    }
    const taskNodes = new Map<string, string>();
    for (const node of ["one", "two"]) {
        const workspace = join(directory, node);
        await mkdir(workspace);
        await chmod(workspace, 0o777);
        await writeFile(join(workspace, "output.txt"), `${node} original output\n`);
        const task = docker(["run", "--detach", "--network", "none", "--user", "65534:65534",
            "--mount", `type=bind,source=${directory}/bundle,target=/opt/agbench/mcp,readonly`,
            "--mount", `type=bind,source=${workspace},target=/workspace`, "--workdir", "/workspace",
            process.env.AGBENCH_MCP_TASK_IMAGE ?? "ubuntu:22.04", "sleep", "infinity"]);
        containers.push(task);
        taskNodes.set(node, task);
    }
    const capability = randomUUID();
    const routed: string[] = [];
    const errors: Error[] = [];
    server.on("connection", socket => {
        sockets.add(socket);
        socket.on("error", error => errors.push(error));
        socket.once("close", () => sockets.delete(socket));
        let pending = Buffer.alloc(0);
        const handshake = (chunk: Buffer) => {
            pending = Buffer.concat([pending, chunk]);
            const newline = pending.indexOf(10);
            if (newline < 0) { if (pending.length > 65536) socket.destroy(new Error("Oversized gateway handshake")); return; }
            socket.removeListener("data", handshake);
            let identity: any;
            try { identity = JSON.parse(pending.subarray(0, newline).toString("utf8")); }
            catch { socket.destroy(new Error("Invalid gateway handshake")); return; }
            const task = taskNodes.get(identity.node);
            if (identity.schema_version !== 1 || identity.token !== capability || !task) {
                socket.destroy(new Error("Invalid gateway capability or node")); return;
            }
            routed.push(identity.node);
            const child = spawn("docker", ["exec", "-i", "--env", "AGBENCH_WORKSPACE_ROOT=/workspace", task, "/opt/agbench/mcp/bin/serve"], { stdio: ["pipe", "pipe", "pipe"] });
            processes.add(child);
            let stderr = "";
            child.stderr.setEncoding("utf8").on("data", chunk => { stderr += chunk; });
            child.on("error", error => { errors.push(error); socket.destroy(); });
            child.stdin.on("error", () => socket.destroy());
            child.once("close", code => { processes.delete(child); if (code && !socket.destroyed) errors.push(new Error(stderr)); socket.end(); });
            socket.once("close", () => { child.stdin.destroy(); child.kill("SIGTERM"); });
            const remainder = pending.subarray(newline + 1);
            if (remainder.length) child.stdin.write(remainder);
            socket.pipe(child.stdin);
            child.stdout.pipe(socket);
        };
        socket.on("data", handshake);
    });
    const socketPath = join(directory, "gateway.sock");
    await new Promise<void>((resolve, reject) => { server.once("error", reject); server.listen(socketPath, resolve); });
    await chmod(socketPath, 0o666);
    await writeFile(join(directory, "nodes.json"), JSON.stringify({
        schema_version: 2, tools: ["read", "bash", "edit", "write", "ls", "find", "grep", "publish_help_artifacts"],
        gateway: { transport: "unix", socket: "/run/lc-gateway/gateway.sock", token: capability },
        nodes: [...taskNodes.keys()].map(id => ({ id, description: `Task node ${id}` })),
    }));
    const files = [
        { node: "two", name: "output.txt", content: "second candidate\n\u03bb\ud83d\ude80\n" },
        { node: "one", name: "output.txt", content: "first candidate\r\n" },
        { node: "two", name: "empty.txt", content: "" },
    ];
    await writeFile(join(directory, "fixture.json"), JSON.stringify({ files, source_sha256: digest(await readFile(join(root, "agents/lc/artifacts.ts"))) }));
    await writeFile(join(directory, "extension.ts"), extension);
    const stdout = await runAgent(["run", "--rm", "--init", "--name", agentName, "--network", "none",
        "--mount", `type=bind,source=${directory},target=/run/lc-gateway,readonly`,
        "--env", "AGBENCH_MCP_NODES_FILE=/run/lc-gateway/nodes.json", "--env", "PI_OFFLINE=1", "--workdir", "/opt/agbench",
        process.env.AGBENCH_PI_IMAGE ?? "agbench/pi:dev", "node", "runtime/pi/node_modules/@earendil-works/pi-coding-agent/dist/cli.js",
        "--mode", "json", "--no-session", "--no-extensions", "--no-skills", "--no-prompt-templates", "--no-tools",
        "--extension", "/run/lc-gateway/extension.ts", "--print", "Offline gateway fixture"]);
    const resultLine = stdout.split("\n").find(line => line.startsWith("LC_GATEWAY_RESULT "));
    assert.ok(resultLine, stdout);
    const result = JSON.parse(resultLine.slice("LC_GATEWAY_RESULT ".length));
    assert.equal(result.artifacts.length, files.length);
    for (const [index, artifact] of result.artifacts.entries()) {
        const file = files[index];
        assert.equal(artifact.node, file.node);
        assert.equal(artifact.name, file.name);
        assert.match(artifact.path, /^\/tmp\/agbench-lc-help-[^/]+\/[^/]+$/);
        assert.equal(artifact.bytes, Buffer.byteLength(file.content));
        assert.equal(artifact.sha256, digest(file.content));
        assert.equal(result.reads.find((read: any) => read.node === file.node && read.name === file.name).content, file.content);
    }
    assert.deepEqual(routed, ["two", "one", "one", "two"]);
    assert.deepEqual(errors, []);
    for (const node of taskNodes.keys()) {
        assert.deepEqual(await readdir(join(directory, node)), ["output.txt"]);
        assert.equal(await readFile(join(directory, node, "output.txt"), "utf8"), `${node} original output\n`);
    }
});
