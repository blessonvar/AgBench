/**
 * Architecture MCP-to-Pi tool adapter.
 *
 * Validate every node against the architecture exact tool contract,
 * register one Pi tool per MCP tool, and route execution using the required
 * `node` argument.
 */

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { consumeStartupDeadline } from "./startup-deadline.js";
import { executionRequestOptions, mapToolContent } from "./tool-execution.js";

import {
	connectMcpNode,
	discoverMcpNodeTools,
	type McpNodeConnection,
} from "./mcp-client.js";
import {
	loadMcpRuntimeConfigFromEnvironment,
	type McpGatewayConfig,
	type McpNodeConfig,
} from "./node-config.js";
import {
	createRoutedToolInventory,
	routeToolArguments,
	type RoutedMcpTool,
} from "./tool-contract.js";


const executionConnections = new Map<
	string,
	Promise<McpNodeConnection>
>();

async function getExecutionConnection(
	gateway: McpGatewayConfig,
	node: McpNodeConfig,
): Promise<McpNodeConnection> {
	let pending =
		executionConnections.get(node.id);

	if (!pending) {
		pending = connectMcpNode(gateway, node);
		executionConnections.set(
			node.id,
			pending,
		);
	}

	try {
		return await pending;
	} catch (error) {
		executionConnections.delete(node.id);
		throw error;
	}
}

async function closeExecutionConnection(
	nodeId: string,
): Promise<void> {
	const pending =
		executionConnections.get(nodeId);

	executionConnections.delete(nodeId);

	if (!pending) {
		return;
	}

	try {
		const { client } = await pending;
		await client.close();
	} catch {
		// The connection has already failed or closed.
	}
}

async function closeAllExecutionConnections():
	Promise<void> {
	const nodeIds = Array.from(
		executionConnections.keys(),
	);

	await Promise.all(
		nodeIds.map(
			(nodeId) =>
				closeExecutionConnection(nodeId),
		),
	);
}

function registerMcpTool(
	pi: ExtensionAPI,
	gateway: McpGatewayConfig,
	routedTool: RoutedMcpTool,
): void {
	pi.registerTool({
		name: routedTool.name,
		label: routedTool.name,
		description: routedTool.description,
		parameters: routedTool.parameters,

		async execute(
			toolCallId,
			parameters,
			signal,
			_onUpdate,
			ctx,
		) {
			const routed = routeToolArguments(
				parameters,
					routedTool.nodes,
				);
			const options = executionRequestOptions(routedTool.mcpTool.name, routed.arguments, signal);
			const connection =
				await getExecutionConnection(
					gateway,
					routed.node,
				);

			let result;

			try {
				result =
					await connection.client.callTool({
						name: routedTool.mcpTool.name,
						arguments:
							routed.arguments,
					}, undefined, options);
			} catch (error) {
				await closeExecutionConnection(
					routed.node.id,
				);
				throw error;
			}

			const mapped = mapToolContent(result.content, ctx.model?.input.includes("image") === true);

			if (result.isError) {
				throw new Error(
					mapped.content.filter((block) => block.type === "text").map((block) => block.text).join("\n")
					|| `MCP tool ${routedTool.name} failed on node ${routed.node.id}`,
				);
			}

			return {
				content: mapped.content,
				details: {
					nodeId: routed.node.id,
					nodeDescription:
						routed.node.description,
					transport: "mcp-gateway-stdio",
					mcpToolName:
						routedTool.mcpTool.name,
					agentToolName:
						routedTool.name,
					toolCallId,
					unsupportedContentTypes: mapped.unsupportedTypes,
				},
			};
		},
	});
}

/**
 * Discover and register the architecture exact tool inventory.
 *
 * @param pi The current Pi extension API.
 * @returns Resolves after all tools are registered.
 * @throws Error if runtime configuration, discovery, inventory, or schema
 * compatibility validation fails.
 */
export default async function registerMcpTools(
	pi: ExtensionAPI,
): Promise<void> {
	const startupDeadlineNs = consumeStartupDeadline();
	const runtime =
		loadMcpRuntimeConfigFromEnvironment();

	const inventories = await Promise.all(
		runtime.nodes.map(async (node) => ({
			node,
			tools:
				await discoverMcpNodeTools(
					runtime.gateway,
					node,
					startupDeadlineNs,
				),
		})),
	);
	const routedTools =
		createRoutedToolInventory(
			runtime.tools,
			inventories,
		);

	for (const routedTool of routedTools) {
		registerMcpTool(
			pi,
			runtime.gateway,
			routedTool,
		);
	}

	pi.on("session_shutdown", async () => {
		await closeAllExecutionConnections();
	});
}
