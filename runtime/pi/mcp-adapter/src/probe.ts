/**
 * Runtime MCP discovery probe.
 *
 * Connect to configured nodes, validate the architecture exact tool
 * contract, and print the routed tool inventory visible to the Agent.
 */

import {
	discoverMcpNodeTools,
} from "./mcp-client.js";
import { consumeStartupDeadline } from "./startup-deadline.js";
import {
	loadMcpRuntimeConfigFromEnvironment,
} from "./node-config.js";
import {
	createRoutedToolInventory,
} from "./tool-contract.js";


async function main(): Promise<void> {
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

	console.log(
		JSON.stringify(
			{
				nodeCount: runtime.nodes.length,
				toolCount: routedTools.length,
				tools: routedTools.map(
					(tool) => ({
						name: tool.name,
						nodes: tool.nodes.map(
							(node) => ({
								id: node.id,
								description:
									node.description,
							}),
						),
						description:
							tool.description,
						inputSchema:
							tool.parameters,
					}),
				),
			},
			null,
			2,
		),
	);
}

main().catch((error: unknown) => {
	const message =
		error instanceof Error
			? error.stack ?? error.message
			: String(error);

	console.error(message);
	process.exitCode = 1;
});
