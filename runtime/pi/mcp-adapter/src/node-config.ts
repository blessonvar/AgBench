import * as fs from "node:fs";
import * as path from "node:path";


/** Agent-visible per-attempt MCP gateway configuration. */
export interface McpGatewayConfig {
	transport: "unix";
	socket: string;
	token: string;
}

/** The public runtime identity of a task environment node. */
export interface McpNodeConfig {
	id: string;
	description: string;
}

/** Architecture exact tool contract, gateway capability, and runtime nodes. */
export interface McpRuntimeConfig {
	tools: string[];
	gateway: McpGatewayConfig;
	nodes: McpNodeConfig[];
}

interface McpRuntimeDocument {
	schema_version: 2;
	tools: string[];
	gateway: McpGatewayConfig;
	nodes: McpNodeConfig[];
}

const NODE_ID_PATTERN = /^[A-Za-z][A-Za-z0-9_-]*$/;
const TOOL_NAME_PATTERN = /^[A-Za-z][A-Za-z0-9_-]*$/;

function requireString(
	value: unknown,
	field: string,
	pattern?: RegExp,
): string {
	if (
		typeof value !== "string"
		|| value.length === 0
		|| (pattern && !pattern.test(value))
	) {
		throw new Error(`Invalid ${field}`);
	}
	return value;
}

function parseGateway(value: unknown): McpGatewayConfig {
	if (
		typeof value !== "object"
		|| value === null
		|| Array.isArray(value)
	) {
		throw new Error("Invalid gateway");
	}
	const record = value as Record<string, unknown>;
	if (record.transport !== "unix") {
		throw new Error("Invalid gateway.transport");
	}
	const socket = requireString(record.socket, "gateway.socket");
	if (!path.isAbsolute(socket)) {
		throw new Error("Invalid gateway.socket");
	}
	return {
		transport: "unix",
		socket,
		token: requireString(record.token, "gateway.token"),
	};
}

function parseNode(value: unknown, index: number): McpNodeConfig {
	if (
		typeof value !== "object"
		|| value === null
		|| Array.isArray(value)
	) {
		throw new Error(`Invalid nodes[${index}]`);
	}
	const record = value as Record<string, unknown>;
	return {
		id: requireString(
			record.id,
			`nodes[${index}].id`,
			NODE_ID_PATTERN,
		),
		description: requireString(
			record.description,
			`nodes[${index}].description`,
		),
	};
}

function parseTools(value: unknown): string[] {
	if (!Array.isArray(value) || value.length === 0) {
		throw new Error("Invalid architecture tool contract");
	}
	const tools = value.map((tool, index) =>
		requireString(tool, `tools[${index}]`, TOOL_NAME_PATTERN),
	);
	if (new Set(tools).size !== tools.length) {
		throw new Error("Duplicate workload tool name");
	}
	return tools;
}

/**
 * Read and validate AgBench runtime MCP configuration.
 *
 * @param configPath Absolute path to the runtime-generated JSON file.
 * @returns Validated exact tools, gateway capability, and public nodes.
 * @throws Error if the file, JSON, schema, or identities are invalid.
 */
export function loadMcpRuntimeConfig(configPath: string): McpRuntimeConfig {
	if (!path.isAbsolute(configPath)) {
		throw new Error(
			"AGBENCH_MCP_NODES_FILE must be an absolute path",
		);
	}
	const document = JSON.parse(
		fs.readFileSync(configPath, "utf-8"),
	) as Partial<McpRuntimeDocument>;
	if (
		document.schema_version !== 2
		|| !Array.isArray(document.nodes)
		|| document.nodes.length === 0
	) {
		throw new Error("Invalid MCP runtime document");
	}
	const tools = parseTools(document.tools);
	const gateway = parseGateway(document.gateway);
	const nodes = document.nodes.map(parseNode);
	const ids = new Set<string>();
	for (const node of nodes) {
		if (ids.has(node.id)) {
			throw new Error(`Duplicate MCP node id: ${node.id}`);
		}
		ids.add(node.id);
	}
	return { tools, gateway, nodes };
}

/** Locate and read runtime MCP configuration from the process environment. */
export function loadMcpRuntimeConfigFromEnvironment(): McpRuntimeConfig {
	const configPath = process.env.AGBENCH_MCP_NODES_FILE;
	if (!configPath) {
		throw new Error("AGBENCH_MCP_NODES_FILE is not set");
	}
	return loadMcpRuntimeConfig(configPath);
}
