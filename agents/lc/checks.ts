import { Type, type Static } from "typebox";
import { Check } from "typebox/value";
import { loadMcpRuntimeConfig, type McpGatewayConfig, type McpNodeConfig } from "../../runtime/pi/mcp-adapter/src/node-config.ts";
import { executionRequestOptions, mapToolContent } from "../../runtime/pi/mcp-adapter/src/tool-execution.ts";

/** Execute an explicit Local check in a task node through its existing bash tool. */
export const RunCheckParameters = Type.Object({
    node: Type.String({ minLength: 1, pattern: "\\S" }),
    command: Type.String({ minLength: 1, pattern: "\\S" }),
    timeout: Type.Optional(Type.Number({ exclusiveMinimum: 0 })),
}, { additionalProperties: false });

/** Task node, check command, and optional execution timeout in seconds. */
export type RunCheck = Static<typeof RunCheckParameters>;

/** A completed command result; passed does not establish semantic correctness. */
export interface RunCheckResult {
    status: "passed" | "failed";
    node: string;
    command: string;
    output: string;
}

interface CheckConnection {
    client: {
        callTool(request: { name: string; arguments: { command: string; timeout?: number } }, schema: undefined,
            options: ReturnType<typeof executionRequestOptions>): Promise<unknown>;
        close(): Promise<void>;
    };
}

/** Injectable connection boundary; production uses the existing Host MCP gateway. */
export interface RunCheckDependencies {
    connect(gateway: McpGatewayConfig, node: McpNodeConfig, deadlineNs: bigint): Promise<CheckConnection>;
}

const dependencies: RunCheckDependencies = {
    async connect(gateway, node, deadlineNs) {
        const { connectMcpNode } = await import("../../runtime/pi/mcp-adapter/src/mcp-client.ts");
        return connectMcpNode(gateway, node, deadlineNs);
    },
};

/** Run a declared check using the task's ordinary MCP bash semantics.
 * @param params Task node, command, and optional timeout in seconds; no paths are rewritten.
 * @param signal Local cancellation or shared attempt deadline.
 * @param env Environment containing the runtime MCP node configuration path.
 * @param boundary Injectable connection factory for alternate transports and tests.
 * @returns Actual command output with passed/failed status; exit-zero semantic failures require report_check.
 * @throws Invalid arguments/configuration, transport failure, malformed results, or cancellation; these are not completed checks.
 * @remarks Every initialized connection is closed. Credentials never enter the returned check evidence.
 */
export async function runCheck(
    params: RunCheck, signal?: AbortSignal, env: NodeJS.ProcessEnv = process.env,
    boundary: RunCheckDependencies = dependencies,
): Promise<RunCheckResult> {
    signal?.throwIfAborted();
    if (!Check(RunCheckParameters, params)) throw new Error("Invalid run_check request.");
    if (!env.AGBENCH_MCP_NODES_FILE) throw new Error("AGBENCH_MCP_NODES_FILE is not set");
    const config = loadMcpRuntimeConfig(env.AGBENCH_MCP_NODES_FILE);
    if (!config.tools.includes("bash")) throw new Error("LC MCP contract is missing bash.");
    const node = config.nodes.find(value => value.id === params.node);
    if (!node) throw new Error(`Unknown task node: ${params.node}`);
    const args = { command: params.command, ...(params.timeout === undefined ? {} : { timeout: params.timeout }) };
    const options = executionRequestOptions("bash", args, signal);
    const connection = await boundary.connect(config.gateway, node, process.hrtime.bigint() + 15_000_000_000n);
    try {
        signal?.throwIfAborted();
        const response = await connection.client.callTool({ name: "bash", arguments: args }, undefined, options);
        signal?.throwIfAborted();
        if (!response || typeof response !== "object") throw new Error("Invalid MCP check result.");
        const result = response as Record<string, unknown>;
        if (!Array.isArray(result.content)) throw new Error("MCP check result is missing content.");
        if (result.isError !== undefined && typeof result.isError !== "boolean") throw new Error("Invalid MCP check status.");
        const output = mapToolContent(result.content, false).content
            .filter(block => block.type === "text").map(block => block.text).join("\n");
        return { status: result.isError ? "failed" : "passed", node: node.id, command: params.command, output };
    } finally {
        await connection.client.close().catch(() => undefined);
    }
}
