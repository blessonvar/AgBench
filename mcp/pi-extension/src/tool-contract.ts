import { isDeepStrictEqual } from "node:util";

import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import type { TSchema } from "typebox";

import type { McpNodeConfig } from "./node-config.js";


const RESERVED_NODE_ARGUMENT = "node";

export interface NodeToolInventory {
	node: McpNodeConfig;
	tools: Tool[];
}

export interface RoutedMcpTool {
	name: string;
	description: string;
	parameters: TSchema;
	nodes: McpNodeConfig[];
	mcpTool: Tool;
}

function mapTools(
	inventory: NodeToolInventory,
): Map<string, Tool> {
	const tools = new Map<string, Tool>();

	for (const tool of inventory.tools) {
		if (tools.has(tool.name)) {
			throw new Error(
				`MCP node ${inventory.node.id} returned duplicate tool: ${tool.name}`,
			);
		}

		tools.set(tool.name, tool);
	}

	return tools;
}

function validateExactToolNames(
	expectedToolNames: string[],
	inventory: NodeToolInventory,
	tools: Map<string, Tool>,
): void {
	const expected = new Set(expectedToolNames);
	const actual = new Set(tools.keys());
	const missing = expectedToolNames.filter(
		(name) => !actual.has(name),
	);
	const unexpected = [...actual].filter(
		(name) => !expected.has(name),
	);

	if (
		missing.length === 0
		&& unexpected.length === 0
	) {
		return;
	}

	const details: string[] = [];

	if (missing.length > 0) {
		details.push(
			`missing tools: ${missing.join(", ")}`,
		);
	}

	if (unexpected.length > 0) {
		details.push(
			`unexpected tools: ${unexpected.join(", ")}`,
		);
	}

	throw new Error(
		`MCP node ${inventory.node.id} tool inventory does not match architecture contract: ${details.join("; ")}`,
	);
}

function validateCompatibleTool(
	baseline: Tool,
	candidate: Tool,
	nodeId: string,
): void {
	if (
		baseline.description !== candidate.description
		|| !isDeepStrictEqual(
			baseline.inputSchema,
			candidate.inputSchema,
		)
		|| !isDeepStrictEqual(
			baseline.outputSchema,
			candidate.outputSchema,
		)
	) {
		throw new Error(
			`MCP tool ${baseline.name} has an incompatible definition on node ${nodeId}`,
		);
	}
}

function injectNodeParameter(
	tool: Tool,
	nodes: McpNodeConfig[],
): TSchema {
	const schema = tool.inputSchema as unknown;

	if (
		typeof schema !== "object"
		|| schema === null
		|| Array.isArray(schema)
	) {
		throw new Error(
			`MCP tool ${tool.name} inputSchema must be an object schema`,
		);
	}

	const record = schema as Record<string, unknown>;

	if (record.type !== "object") {
		throw new Error(
			`MCP tool ${tool.name} inputSchema.type must be object`,
		);
	}

	const propertiesValue =
		record.properties ?? {};

	if (
		typeof propertiesValue !== "object"
		|| propertiesValue === null
		|| Array.isArray(propertiesValue)
	) {
		throw new Error(
			`MCP tool ${tool.name} inputSchema.properties must be an object`,
		);
	}

	const properties =
		propertiesValue as Record<string, unknown>;
	const requiredValue = record.required ?? [];

	if (
		!Array.isArray(requiredValue)
		|| !requiredValue.every(
			(value) => typeof value === "string",
		)
	) {
		throw new Error(
			`MCP tool ${tool.name} inputSchema.required must be a string array`,
		);
	}

	if (
		Object.hasOwn(
			properties,
			RESERVED_NODE_ARGUMENT,
		)
		|| requiredValue.includes(
			RESERVED_NODE_ARGUMENT,
		)
	) {
		throw new Error(
			`MCP tool ${tool.name} uses reserved argument: node`,
		);
	}

	const nodeDescription = [
		"Target task environment node.",
		...nodes.map(
			(node) =>
				`${node.id}: ${node.description}`,
		),
	].join("\n");

	return {
		...record,
		properties: {
			node: {
				type: "string",
				enum: nodes.map((node) => node.id),
				description: nodeDescription,
			},
			...properties,
		},
		required: [
			RESERVED_NODE_ARGUMENT,
			...requiredValue,
		],
	} as TSchema;
}

function routedDescription(
	tool: Tool,
	nodes: McpNodeConfig[],
): string {
	return [
		tool.description
			?? `Execute MCP tool ${tool.name}.`,
		[
			"Available nodes:",
			...nodes.map(
				(node) =>
					`- ${node.id}: ${node.description}`,
			),
		].join("\n"),
	].join("\n\n");
}

/**
 * Validate the architecture exact tool contract and cross-node compatibility.
 *
 * @param expectedToolNames Ordered exact names from the architecture declaration.
 * @param inventories Discovery results for each configured node.
 * @returns Agent-visible routed tools in architecture declaration order.
 * @throws Error for mismatched inventories, incompatible schemas, or use of reserved `node`.
 */
export function createRoutedToolInventory(
	expectedToolNames: string[],
	inventories: NodeToolInventory[],
): RoutedMcpTool[] {
	if (
		expectedToolNames.length === 0
		|| inventories.length === 0
	) {
		throw new Error(
			"Tool contract and node inventories must not be empty",
		);
	}

	const mapped = inventories.map(
		(inventory) => {
			if (inventory.tools.length === 0) {
				throw new Error(
					`MCP node ${inventory.node.id} exposed no tools`,
				);
			}

			const tools = mapTools(inventory);
			validateExactToolNames(
				expectedToolNames,
				inventory,
				tools,
			);
			return { inventory, tools };
		},
	);
	const baseline = mapped[0];

	return expectedToolNames.map((name) => {
		const baselineTool =
			baseline.tools.get(name);

		if (!baselineTool) {
			throw new Error(
				`Missing baseline MCP tool: ${name}`,
			);
		}

		for (const candidate of mapped.slice(1)) {
			const candidateTool =
				candidate.tools.get(name);

			if (!candidateTool) {
				throw new Error(
					`Missing MCP tool ${name} on node ${candidate.inventory.node.id}`,
				);
			}

			validateCompatibleTool(
				baselineTool,
				candidateTool,
				candidate.inventory.node.id,
			);
		}

		const nodes = mapped.map(
			(value) => value.inventory.node,
		);

		return {
			name,
			description: routedDescription(
				baselineTool,
				nodes,
			),
			parameters: injectNodeParameter(
				baselineTool,
				nodes,
			),
			nodes,
			mcpTool: baselineTool,
		};
	});
}

/**
 * Extract the target node and original MCP arguments from Agent tool parameters.
 *
 * @param parameters Routed tool arguments submitted by the Agent.
 * @param nodes Nodes available to the current tool.
 * @returns The target node and arguments with reserved `node` removed.
 * @throws Error if parameters or node selection are invalid.
 */
export function routeToolArguments(
	parameters: unknown,
	nodes: McpNodeConfig[],
): {
	node: McpNodeConfig;
	arguments: Record<string, unknown>;
} {
	if (
		typeof parameters !== "object"
		|| parameters === null
		|| Array.isArray(parameters)
	) {
		throw new Error(
			"Tool parameters must be an object",
		);
	}

	const record =
		parameters as Record<string, unknown>;
	const nodeId = record.node;

	if (
		typeof nodeId !== "string"
		|| nodeId.length === 0
	) {
		throw new Error(
			"Tool argument node must be a non-empty string",
		);
	}

	const node = nodes.find(
		(candidate) => candidate.id === nodeId,
	);

	if (!node) {
		throw new Error(
			`Unknown tool node: ${nodeId}`,
		);
	}

	const mcpArguments = Object.fromEntries(
		Object.entries(record).filter(
			([name]) =>
				name !== RESERVED_NODE_ARGUMENT,
		),
	);

	return {
		node,
		arguments: mcpArguments,
	};
}
