import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createPersistentChild } from "../../runtime/pi/persistent-child.ts";
import { registerLocalCloud } from "./controller.ts";

/** Register LC-owned Local control and a lazy Cloud specialist retained within each task.
 * @param pi Extension API of the Local parent session.
 * @returns No return value; Cloud starts on an admitted consultation or a mandatory review.
 * @throws Prevents loading if architecture prompts or configuration are invalid.
 */
export default function extension(pi: ExtensionAPI): void {
    const prompt = (name: string) => readFileSync(new URL(`./prompts/${name}.md`, import.meta.url), "utf8");
    const systemPrompt = `${prompt("specialist")}\n\n${prompt("child")}`;
    registerLocalCloud(pi, () => createPersistentChild({
        policyId: "local-executor-cloud-specialist", role: "specialist", systemPrompt,
        extensions: [fileURLToPath(new URL("./specialist.ts", import.meta.url))],
    }), prompt("parent"));
}
