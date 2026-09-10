import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createPersistentChild } from "../../runtime/pi/persistent-child.ts";
import { registerCloudLocal } from "./controller.ts";

/** Register this architecture's persistent Local Executor and Cloud scheduling entry point.
 * @param pi Extension API of the current Cloud Pi session.
 * @returns No return value; starts Local on the first execute_local call and closes it when the session finishes.
 * @throws Prevents loading when prompts or configuration are missing.
 */
export default function extension(pi: ExtensionAPI): void {
    const prompt = (name: string) => readFileSync(new URL(`./prompts/${name}.md`, import.meta.url), "utf8");
    const executor = createPersistentChild({
        policyId: "cloud-planner-local-executor", role: "executor",
        systemPrompt: `${prompt("worker")}\n\n${prompt("child")}`,
        extensions: [fileURLToPath(new URL("./executor.ts", import.meta.url))],
    });
    registerCloudLocal(pi, executor, prompt("parent"));
}
