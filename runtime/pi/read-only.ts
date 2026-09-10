import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

/** Restrict a child to read or disable all tools, without inferring bash command side effects.
 * @param pi Extension API of the current child.
 * @param access Access fixed by the launcher through PI_CHILD_TOOL_ACCESS; defaults to read_only.
 * @returns No return value; registers active tools and pre-execution guards.
 * @throws Throws Error when access is invalid.
 */
export default function registerReadOnly(pi: ExtensionAPI, access = process.env.PI_CHILD_TOOL_ACCESS ?? "read_only"): void {
	if (!["read_only", "none"].includes(access)) throw new Error("Invalid PI_CHILD_TOOL_ACCESS");
	const allowed = access === "none" ? [] : ["read"];
	pi.on("session_start", () => {
		pi.setActiveTools(pi.getAllTools().filter((tool) => allowed.includes(tool.name)).map((tool) => tool.name));
	});
	pi.on("tool_call", (event) => {
		if (!allowed.includes(event.toolName)) return { block: true, reason: `Child tool access is ${access}.` };
	});
}
