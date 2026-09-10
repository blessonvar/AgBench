import assert from "node:assert/strict";
import test from "node:test";
import registerReadOnly from "../../../../../runtime/pi/read-only.ts";

test("generic tool-free guard hides and rejects all tools, including unexpected extensions", () => {
    const handlers = new Map<string, Function>();
    let active: string[] = ["read"];
    registerReadOnly({ on: (name: string, fn: Function) => handlers.set(name, fn),
        getAllTools: () => ["read", "bash", "unexpected"].map(name => ({ name })), setActiveTools: (names: string[]) => { active = names; },
    } as any, "none");
    handlers.get("session_start")!(); assert.deepEqual(active, []);
    for (const toolName of ["read", "bash", "unexpected"]) assert.equal(handlers.get("tool_call")!({ toolName }).block, true);
    assert.throws(() => registerReadOnly({} as any, "invalid"), /Invalid/);
});
