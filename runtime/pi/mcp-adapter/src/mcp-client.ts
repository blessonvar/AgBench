/** MCP client transport routed through the Host-owned per-attempt gateway. */

import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import { startupRequestOptions } from "./startup-deadline.js";

import type {
	McpGatewayConfig,
	McpNodeConfig,
} from "./node-config.js";


const GATEWAY_BRIDGE =
	"/opt/agbench/runtime/pi/mcp-adapter/gateway-stdio.mjs";

/** An initialized task environment MCP connection. */
export interface McpNodeConnection {
	node: McpNodeConfig;
	client: Client;
	transport: StdioClientTransport;
}

/**
 * Connect to the specified task environment node through the Host gateway.
 *
 * @param gateway The per-attempt Unix socket capability issued by the Runner.
 * @param node A validated public MCP node identity.
 * @param startupDeadlineNs Shared discovery deadline; omit for normal execution connection timeouts.
 * @returns A connection with MCP initialization complete.
 * @throws Error if connection fails or the startup budget is exhausted.
 */
export async function connectMcpNode(
	gateway: McpGatewayConfig,
	node: McpNodeConfig,
	startupDeadlineNs?: bigint,
): Promise<McpNodeConnection> {
	const transport = new StdioClientTransport({
		command: "node",
		args: [
			GATEWAY_BRIDGE,
			gateway.socket,
			gateway.token,
			node.id,
		],
		stderr: "inherit",
	});
	const client = new Client({
		name: `agbench-pi-${node.id}`,
		version: "0.1.0",
	});
	try {
		await client.connect(transport, startupDeadlineNs === undefined
			? undefined : startupRequestOptions(startupDeadlineNs));
	} catch (error) {
		await client.close().catch(() => undefined);
		throw error;
	}
	return { node, client, transport };
}

/**
 * Discover all tools on a node and close the connection; all pages share one startup budget.
 * @param gateway The gateway capability issued by the Runner.
 * @param node The node to discover.
 * @param startupDeadlineNs Monotonic deadline shared by all nodes/pages.
 * @returns MCP tool inventory.
 * @throws Error if MCP fails or the budget is exhausted.
 */
export async function discoverMcpNodeTools(
	gateway: McpGatewayConfig,
	node: McpNodeConfig,
	startupDeadlineNs: bigint,
): Promise<Tool[]> {
	const { client } = await connectMcpNode(gateway, node, startupDeadlineNs);
	try {
		const tools: Tool[] = [];
		let cursor: string | undefined;
		do {
			const page = await client.listTools(
				cursor === undefined ? undefined : { cursor },
				startupRequestOptions(startupDeadlineNs),
			);
			tools.push(...page.tools);
			cursor = page.nextCursor;
		} while (cursor !== undefined);
		return tools;
	} finally {
		await client.close();
	}
}
