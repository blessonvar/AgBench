import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { loadMcpRuntimeConfig } from "../src/node-config.js";


function writeConfig(document: unknown): {
	path: string;
	cleanup: () => void;
} {
	const directory = mkdtempSync(join(tmpdir(), "agbench-node-config-"));
	const path = join(directory, "nodes.json");
	writeFileSync(path, JSON.stringify(document));
	return {
		path,
		cleanup: () => rmSync(directory, { recursive: true, force: true }),
	};
}

function document(overrides: Record<string, unknown> = {}): object {
	return {
		schema_version: 2,
		tools: ["read"],
		gateway: {
			transport: "unix",
			socket: "/run/agbench/runtime/mcp-gateway.sock",
			token: "fixture-token",
		},
		nodes: [
			{
				id: "workspace",
				description: "Contains the input file.",
			},
		],
		...overrides,
	};
}

test("loads an authority-free schema version 2 config", () => {
	const fixture = writeConfig(document());
	try {
		assert.deepEqual(loadMcpRuntimeConfig(fixture.path), {
			tools: ["read"],
			gateway: {
				transport: "unix",
				socket: "/run/agbench/runtime/mcp-gateway.sock",
				token: "fixture-token",
			},
			nodes: [
				{
					id: "workspace",
					description: "Contains the input file.",
				},
			],
		});
	} finally {
		fixture.cleanup();
	}
});

test("rejects duplicate node IDs", () => {
	const fixture = writeConfig(document({
		nodes: [
			{ id: "workspace", description: "First." },
			{ id: "workspace", description: "Second." },
		],
	}));
	try {
		assert.throws(
			() => loadMcpRuntimeConfig(fixture.path),
			/Duplicate MCP node id/,
		);
	} finally {
		fixture.cleanup();
	}
});

test("requires node description and portable ID", () => {
	for (const nodes of [
		[{ id: "workspace" }],
		[{ id: "1-node", description: "Invalid." }],
	]) {
		const fixture = writeConfig(document({ nodes }));
		try {
			assert.throws(() => loadMcpRuntimeConfig(fixture.path));
		} finally {
			fixture.cleanup();
		}
	}
});

test("requires a Unix gateway with absolute socket and token", () => {
	for (const gateway of [
		{ transport: "tcp", socket: "/run/gateway.sock", token: "x" },
		{ transport: "unix", socket: "relative.sock", token: "x" },
		{ transport: "unix", socket: "/run/gateway.sock", token: "" },
	]) {
		const fixture = writeConfig(document({ gateway }));
		try {
			assert.throws(() => loadMcpRuntimeConfig(fixture.path));
		} finally {
			fixture.cleanup();
		}
	}
});

test("requires unique portable workload tools", () => {
	for (const tools of [[], ["read", "read"], ["read file"]]) {
		const fixture = writeConfig(document({ tools }));
		try {
			assert.throws(() => loadMcpRuntimeConfig(fixture.path));
		} finally {
			fixture.cleanup();
		}
	}
});
