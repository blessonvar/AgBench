import scripted from "./scripted.ts";

/** Load the real LC Local controller with offline responses and task MCP tools. */
export default function localScripted(pi: any): Promise<void> {
    return scripted(pi, "local");
}
