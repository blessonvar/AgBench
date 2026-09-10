/** Architecture-owned Pi tools executed through MCP stdio inside a task container. */
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { createArtifactPublisher } from "./publisher.mjs";
import { createCodingTools, createReadOnlyTools } from "@earendil-works/pi-coding-agent";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";

/**
 * Create pinned Pi tools and the internal LC artifact publisher for a workspace. The task container enforces path isolation; this only sets cwd.
 * @param {string} workspaceRoot Working directory inside the task.
 * @returns {ReadonlyMap<string, object>} Tool registry.
 */
export function createPiToolRegistry(workspaceRoot) {
  return new Map([...createCodingTools(workspaceRoot), ...createReadOnlyTools(workspaceRoot), createArtifactPublisher(workspaceRoot)].map(tool => [tool.name, tool]));
}

/**
 * Convert the registry to an MCP inventory while preserving Pi tool names and JSON Schema.
 * @param {ReturnType<typeof createPiToolRegistry>} registry Tools owned by the current architecture.
 * @returns {Array<object>} Tool declarations for the tools/list response.
 */
export function listMcpTools(registry) {
  return Array.from(registry.values(), tool => ({
    name: tool.name, description: tool.description, inputSchema: tool.parameters,
  }));
}

/**
 * Execute a Pi tool and propagate MCP cancellation to its execution.
 * @param {ReturnType<typeof createPiToolRegistry>} registry Tool registry.
 * @param {string} name exact tool name.
 * @param {object} args tool arguments.
 * @param {AbortSignal} [signal] request cancellation.
 * @returns {Promise<object>} MCP content; unknown tools and execution failures return isError.
 */
export async function callPiTool(registry, name, args, signal) {
  const tool = registry.get(name);
  if (!tool) return toolError(`Unknown tool: ${name}`);
  try {
    const result = await tool.execute(randomUUID(), args, signal);
    return { content: result.content };
  } catch (error) {
    return toolError(error instanceof Error ? error.message : String(error));
  }
}

/**
 * Create an MCP server without connecting a transport.
 * @param {string} workspaceRoot task working directory.
 * @returns {Server} Server with tools/list and tools/call handlers registered.
 */
export function createMcpServer(workspaceRoot) {
  const registry = createPiToolRegistry(workspaceRoot);
  const server = new Server({ name: "agbench-lc-pi-tools", version: "0.1.0" }, { capabilities: { tools: {} } });
  server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: listMcpTools(registry) }));
  server.setRequestHandler(CallToolRequestSchema, async (request, extra) =>
    callPiTool(registry, request.params.name, request.params.arguments ?? {}, extra.signal));
  return server;
}

/**
 * Start a stdio server in AGBENCH_WORKSPACE_ROOT or the current cwd; propagate startup errors.
 * @returns {Promise<void>} Completes when stdin closes.
 */
export async function main() {
  process.env.PI_OFFLINE ??= "1";
  const server = createMcpServer(process.env.AGBENCH_WORKSPACE_ROOT ?? process.cwd());
  await server.connect(new StdioServerTransport());
  process.stdin.resume();
  await once(process.stdin, "end");
  await server.close();
}

function toolError(text) {
  return { content: [{ type: "text", text }], isError: true };
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) await main();
