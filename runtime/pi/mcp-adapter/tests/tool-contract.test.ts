import assert from "node:assert/strict";
import test from "node:test";

import type { Tool } from "@modelcontextprotocol/sdk/types.js";

import type { McpNodeConfig } from "../src/node-config.js";
import {
	createRoutedToolInventory,
	routeToolArguments,
} from "../src/tool-contract.js";


function node(id: string): McpNodeConfig {
	return {
		id,
		description: `Purpose of ${id}.`,
	};
}

function tool(
	name: string,
	inputSchema: Tool["inputSchema"] = {
		type: "object",
		properties: {
			path: { type: "string" },
		},
		required: ["path"],
	},
): Tool {
	return {
		name,
		description: `Execute ${name}.`,
		inputSchema,
	};
}

test("injects required node for a single node", () => {
	const routed = createRoutedToolInventory(
		["read"],
		[
			{
				node: node("workspace"),
				tools: [tool("read")],
			},
		],
	);

	assert.equal(routed.length, 1);
	assert.equal(routed[0].name, "read");
	assert.deepEqual(
		routed[0].parameters,
		{
			type: "object",
			properties: {
				node: {
					type: "string",
					enum: ["workspace"],
					description: [
						"Target task environment node.",
						"workspace: Purpose of workspace.",
					].join("\n"),
				},
				path: { type: "string" },
			},
			required: ["node", "path"],
		},
	);
});

test("merges identical tools across nodes", () => {
	const routed = createRoutedToolInventory(
		["read", "write"],
		[
			{
				node: node("node_1"),
				tools: [
					tool("read"),
					tool("write"),
				],
			},
			{
				node: node("node_2"),
				tools: [
					tool("write"),
					tool("read"),
				],
			},
		],
	);

	assert.deepEqual(
		routed.map((value) => value.name),
		["read", "write"],
	);
	assert.deepEqual(
		(
			routed[0].parameters as {
				properties: {
					node: { enum: string[] };
				};
			}
		).properties.node.enum,
		["node_1", "node_2"],
	);
});

test("rejects missing and unexpected tools", () => {
	assert.throws(
		() =>
			createRoutedToolInventory(
				["read", "write"],
				[
					{
						node: node("node_1"),
						tools: [tool("read")],
					},
				],
			),
		/missing tools: write/,
	);

	assert.throws(
		() =>
			createRoutedToolInventory(
				["read"],
				[
					{
						node: node("node_1"),
						tools: [
							tool("read"),
							tool("write"),
						],
					},
				],
			),
		/unexpected tools: write/,
	);
});

test("rejects incompatible definitions", () => {
	assert.throws(
		() =>
			createRoutedToolInventory(
				["read"],
				[
					{
						node: node("node_1"),
						tools: [tool("read")],
					},
					{
						node: node("node_2"),
						tools: [
							tool("read", {
								type: "object",
								properties: {
									file: {
										type: "string",
									},
								},
								required: ["file"],
							}),
						],
					},
				],
			),
		/incompatible definition on node node_2/,
	);
});

test("rejects reserved node argument", () => {
	assert.throws(
		() =>
			createRoutedToolInventory(
				["read"],
				[
					{
						node: node("workspace"),
						tools: [
							tool("read", {
								type: "object",
								properties: {
									node: {
										type: "string",
									},
								},
							}),
						],
					},
				],
			),
		/uses reserved argument: node/,
	);
});

test("routes and removes node from MCP arguments", () => {
	const nodes = [
		node("node_1"),
		node("node_2"),
	];
	const routed = routeToolArguments(
		{
			node: "node_2",
			path: "hello-2.md",
			limit: 10,
		},
		nodes,
	);

	assert.equal(routed.node.id, "node_2");
	assert.deepEqual(
		routed.arguments,
		{
			path: "hello-2.md",
			limit: 10,
		},
	);

	assert.throws(
		() =>
			routeToolArguments(
				{ node: "unknown" },
				nodes,
			),
		/Unknown tool node: unknown/,
	);
});
