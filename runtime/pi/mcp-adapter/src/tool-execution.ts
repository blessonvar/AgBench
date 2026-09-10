/** MCP execution timeouts and typed content handling, independent of startup budgets. */
import type { RequestOptions } from "@modelcontextprotocol/sdk/shared/protocol.js";
import { CallToolResultSchema } from "@modelcontextprotocol/sdk/types.js";

const DEFAULT_EXECUTION_TIMEOUT_MS = 2 * 60 * 60 * 1000;
const TRANSPORT_GRACE_MS = 5000;
type PiContent = { type: "text"; text: string }
	| { type: "image"; data: string; mimeType: string };

/**
 * Set an explicit tools/call timeout while preserving Pi cancellation.
 * @param name MCP tool name; only bash timeout is interpreted as execution seconds.
 * @param args Tool arguments with node already removed.
 * @param signal Pi abort signal; the Runner attempt deadline still takes precedence.
 * @returns SDK options; explicit bash timeouts add 5s for transport, otherwise default to 2h.
 * @throws RangeError if bash timeout is invalid or exceeds the Node timer range.
 */
export function executionRequestOptions(
	name: string, args: Record<string, unknown>, signal?: AbortSignal,
): RequestOptions {
	let timeout = DEFAULT_EXECUTION_TIMEOUT_MS;
	if (name === "bash" && args.timeout !== undefined) {
		if (typeof args.timeout !== "number" || !Number.isFinite(args.timeout) || args.timeout <= 0) {
			throw new RangeError("bash timeout must be finite and positive");
		}
		timeout = Math.ceil(args.timeout * 1000) + TRANSPORT_GRACE_MS;
		if (timeout > 2_147_483_647) throw new RangeError("bash timeout exceeds Node timer range");
	}
	signal?.throwIfAborted();
	return { timeout, signal };
}

/**
 * Preserve text/image types without encoding binary payloads as model text context.
 * @param blocks MCP result content.
 * @param acceptsImages Whether the current provider/model declares image input support.
 * @returns Pi content and undelivered types; unsupported content receives an explicit diagnostic.
 * @throws If the returned content violates the MCP result schema.
 */
export function mapToolContent(
	blocks: unknown, acceptsImages: boolean,
): { content: PiContent[]; unsupportedTypes: string[] } {
	const content: PiContent[] = [];
	const unsupportedTypes: string[] = [];
	for (const block of CallToolResultSchema.parse({ content: blocks }).content) {
		if (block.type === "text") {
			content.push({ type: "text", text: block.text });
		} else if (block.type === "image" && acceptsImages) {
			content.push({ type: "image", data: block.data, mimeType: block.mimeType });
		} else {
			unsupportedTypes.push(block.type);
			content.push({ type: "text", text: block.type === "image"
				? "Image content was not delivered: the selected model does not declare image input support. Use available image-processing tools; reading encoded bytes is not visual inspection."
				: `MCP content type '${block.type}' is not supported by this adapter; its payload was not delivered.` });
		}
	}
	return { content, unsupportedTypes };
}
