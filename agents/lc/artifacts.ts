import { createHash } from "node:crypto";
import { posix } from "node:path";
import { loadMcpRuntimeConfigFromEnvironment, type McpRuntimeConfig, type McpGatewayConfig, type McpNodeConfig } from "../../mcp/pi-extension/src/node-config.ts";
import type { HelpReport, HelpSubmission } from "./contract.ts";

interface PublicationConnection {
    client: {
        callTool(request: { name: string; arguments: { files: { name: string; content: string }[] } }, schema: undefined,
            options: { signal?: AbortSignal; timeout: number }): Promise<unknown>;
        close(): Promise<void>;
    };
}

/** Injectable MCP boundary for artifact publication tests and alternate gateway transports. */
export interface ArtifactPublisherDependencies {
    loadConfig(): McpRuntimeConfig;
    connect(gateway: McpGatewayConfig, node: McpNodeConfig, deadlineNs: bigint): Promise<PublicationConnection>;
}

const dependencies: ArtifactPublisherDependencies = {
    loadConfig: loadMcpRuntimeConfigFromEnvironment,
    async connect(gateway, node, deadlineNs) {
        const { connectMcpNode } = await import("../../mcp/pi-extension/src/mcp-client.ts");
        return connectMcpNode(gateway, node, deadlineNs);
    },
};

async function connectWithCancellation(pending: Promise<PublicationConnection>, signal?: AbortSignal): Promise<PublicationConnection> {
    if (!signal) return pending;
    return new Promise((resolve, reject) => {
        let canceled = false;
        const onAbort = () => { canceled = true; reject(signal.reason ?? new Error("Artifact publication aborted.")); };
        signal.addEventListener("abort", onAbort, { once: true });
        if (signal.aborted) onAbort();
        pending.then((connection) => {
            signal.removeEventListener("abort", onAbort);
            if (canceled) void connection.client.close().catch(() => undefined);
            else resolve(connection);
        }, (error) => {
            signal.removeEventListener("abort", onAbort);
            if (!canceled) reject(error);
        });
    });
}

function receipts(result: unknown, files: HelpSubmission["artifacts"], node: string): HelpReport["artifacts"] {
    if (!result || typeof result !== "object") throw new Error("Invalid artifact publication result.");
    const response = result as Record<string, unknown>;
    if (response.isError) throw new Error(`Artifact publication failed on node ${node}.`);
    const content = response.content;
    if (!Array.isArray(content) || content.length !== 1 || content[0]?.type !== "text" || typeof content[0]?.text !== "string") {
        throw new Error("Artifact publisher must return one JSON text block.");
    }
    const payload = JSON.parse(content[0].text);
    if (!payload || typeof payload !== "object" || Object.keys(payload).length !== 1 || !Array.isArray(payload.artifacts)
        || payload.artifacts.length !== files.length) throw new Error("Artifact publisher returned an incomplete receipt set.");
    const requested = new Map(files.map((file) => [file.name, file]));
    const paths = new Set<string>();
    return payload.artifacts.map((value: unknown) => {
        if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Invalid artifact receipt.");
        const item = value as Record<string, unknown>;
        const fields = ["path", "name", "bytes", "sha256"];
        if (Object.keys(item).length !== fields.length || fields.some((field) => !Object.hasOwn(item, field))) throw new Error("Invalid artifact receipt fields.");
        const file = typeof item.name === "string" ? requested.get(item.name) : undefined;
        if (!file) throw new Error("Artifact publisher returned an unknown or duplicate filename.");
        requested.delete(file.name);
        const path = item.path;
        if (typeof path !== "string" || !posix.isAbsolute(path) || path.length > 4096 || path.includes("\\")
            || /[\u0000-\u001f\u007f]/.test(path) || path.split("/").some((part) => part === ".." || part === ".")
            || posix.normalize(path) !== path || posix.basename(path) !== file.name || paths.has(path)
            || ["/tests", "/logs/verifier"].some((root) => path === root || path.startsWith(`${root}/`))) {
            throw new Error("Artifact publisher returned an invalid absolute file path.");
        }
        paths.add(path);
        const bytes = Buffer.byteLength(file.content, "utf8");
        const sha256 = createHash("sha256").update(file.content, "utf8").digest("hex");
        if (item.bytes !== bytes || item.sha256 !== sha256) throw new Error("Artifact publisher receipt does not match the submitted bytes.");
        return { node, path, name: file.name, bytes, sha256 };
    });
}

/** Publish validated proposal files into task nodes and verify their exact content receipts.
 * @param files Validated submission artifacts; names are basenames, and each node/name pair is unique.
 * @param signal Consultation cancellation; the shared attempt deadline takes precedence.
 * @param boundary Injectable configuration and connection functions; production uses the Host MCP gateway.
 * @returns Task-node references in input order, with byte length and SHA-256 for every published file.
 * @throws Rejects invalid nodes, protocol errors, mismatched receipts, timeout, or cancellation. Earlier node batches may remain after a later failure.
 * @remarks No filesystem path from this result refers to the Agent container. Empty submissions do not open a gateway connection.
 */
export async function publishHelpArtifacts(
    files: HelpSubmission["artifacts"], signal?: AbortSignal,
    boundary: ArtifactPublisherDependencies = dependencies,
): Promise<HelpReport["artifacts"]> {
    signal?.throwIfAborted();
    if (!files.length) return [];
    const config = boundary.loadConfig();
    if (!config.tools.includes("publish_help_artifacts")) throw new Error("LC MCP contract is missing publish_help_artifacts.");
    const nodes = new Map(config.nodes.map((node) => [node.id, node]));
    const groups = new Map<string, HelpSubmission["artifacts"]>();
    const identities = new Set<string>();
    for (const file of files) {
        if (!nodes.has(file.node)) throw new Error(`Unknown task node: ${file.node}`);
        const identity = `${file.node}/${file.name}`;
        if (identities.has(identity)) throw new Error("Duplicate artifact node/name pair.");
        identities.add(identity);
        const batch = groups.get(file.node) ?? [];
        batch.push(file);
        groups.set(file.node, batch);
    }
    const published = new Map<string, HelpReport["artifacts"][number]>();
    for (const [node, batch] of groups) {
        signal?.throwIfAborted();
        const connection = await connectWithCancellation(boundary.connect(config.gateway, nodes.get(node)!,
            process.hrtime.bigint() + 15_000_000_000n), signal);
        try {
            signal?.throwIfAborted();
            const result = await connection.client.callTool({
                name: "publish_help_artifacts", arguments: { files: batch.map(({ name, content }) => ({ name, content })) },
            }, undefined, { signal, timeout: 60_000 });
            signal?.throwIfAborted();
            for (const artifact of receipts(result, batch, node)) published.set(`${node}/${artifact.name}`, artifact);
        } finally {
            await connection.client.close().catch(() => undefined);
        }
    }
    signal?.throwIfAborted();
    return files.map((file) => published.get(`${file.node}/${file.name}`)!);
}
