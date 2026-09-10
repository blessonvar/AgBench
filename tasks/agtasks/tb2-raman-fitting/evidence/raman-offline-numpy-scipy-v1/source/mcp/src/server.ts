/** Terminal-Bench 2 workload-local Pi coding tools MCP server. */

import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createCodingTools } from "@earendil-works/pi-coding-agent";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
  type CallToolResult,
  type Tool as McpTool,
} from "@modelcontextprotocol/sdk/types.js";

const DEFAULT_WORKSPACE_ROOT = "/app";
type PiTool = ReturnType<typeof createCodingTools>[number];
type PiToolRegistry = ReadonlyMap<string, PiTool>;

/** 为一个 task workspace 创建 Pi 默认 coding tools registry. */
export function createPiToolRegistry(workspaceRoot: string): PiToolRegistry {
  return new Map(createCodingTools(workspaceRoot).map((tool) => [tool.name, tool]));
}

/** 将 Pi declarations无损映射为 MCP tool inventory. */
export function listMcpTools(registry: PiToolRegistry): McpTool[] {
  return Array.from(registry.values(), (tool) => ({
    name: tool.name,
    description: tool.description,
    inputSchema: tool.parameters as McpTool["inputSchema"],
  }));
}

/** 执行一个 pinned Pi tool并映射为MCP result. */
export async function callPiTool(
  registry: PiToolRegistry,
  name: string,
  args: Record<string, unknown>,
  signal?: AbortSignal,
): Promise<CallToolResult> {
  const tool = registry.get(name);
  if (tool === undefined) return toolError(`Unknown tool: ${name}`);
  try {
    const result = await tool.execute(randomUUID(), args, signal);
    return { content: result.content };
  } catch (error: unknown) {
    return toolError(error instanceof Error ? error.message : String(error));
  }
}

/** 创建注册tools/list和tools/call handlers的MCP server. */
export function createMcpServer(workspaceRoot: string): Server {
  const registry = createPiToolRegistry(workspaceRoot);
  const server = new Server(
    { name: "effbench-tb2-pi-tools", version: "0.1.0" },
    { capabilities: { tools: {} } },
  );
  server.setRequestHandler(ListToolsRequestSchema, async () => ({
    tools: listMcpTools(registry),
  }));
  server.setRequestHandler(CallToolRequestSchema, async (request, extra) =>
    callPiTool(
      registry,
      request.params.name,
      request.params.arguments ?? {},
      extra.signal,
    ),
  );
  return server;
}

/** 通过stdio启动workload MCP server. */
export async function main(): Promise<void> {
  const workspaceRoot = process.env.EFFBENCH_WORKSPACE_ROOT ?? DEFAULT_WORKSPACE_ROOT;
  const server = createMcpServer(workspaceRoot);
  await server.connect(new StdioServerTransport());
  process.stdin.resume();
  await once(process.stdin, "end");
}

function toolError(message: string): CallToolResult {
  return { content: [{ type: "text", text: message }], isError: true };
}
