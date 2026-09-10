import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cp, mkdtemp, mkdir, readFile, realpath, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const root = fileURLToPath(new URL("../../../../../", import.meta.url));
for (const architecture of ["sl", "sc", "cl", "lc"]) {
  test(`${architecture}: frozen dependency links remain internal after relocation`, async t => {
    const temporary = await mkdtemp(join(tmpdir(), "agbench-bundle-layout-"));
    t.after(() => rm(temporary, { recursive: true, force: true }));
    const project = join(temporary, "project");
    const source = join(project, "agents/custom/mcp");
    const packageDirectory = join(project, "node_modules/.pnpm/demo@1.0.0/node_modules/@example/demo");
    const sourceLink = join(source, "node_modules/@example/demo");
    await mkdir(packageDirectory, { recursive: true });
    await mkdir(dirname(sourceLink), { recursive: true });
    await writeFile(join(packageDirectory, "value.txt"), "exact locked bytes\n");
    await symlink(relative(dirname(sourceLink), packageDirectory), sourceLink);
    await writeFile(join(source, "package.json"), JSON.stringify({ files: ["server.mjs", "publisher.mjs"], dependencies: { "@example/demo": "1.0.0" } }));
    await writeFile(join(source, "server.mjs"), "export const example = 1;\n");
    await writeFile(join(source, "publisher.mjs"), "export const publisher = 1;\n");
    await cp(join(root, "agents", architecture, "mcp/package-bundle.mjs"), join(source, "package-bundle.mjs"));
    const bundle = join(temporary, "bundle");
    const result = spawnSync(process.execPath, [join(source, "package-bundle.mjs"), bundle], { encoding: "utf8" });
    assert.equal(result.status, 0, result.stderr);
    await rm(project, { recursive: true });
    assert.equal(await readFile(join(bundle, "node_modules/@example/demo/value.txt"), "utf8"), "exact locked bytes\n");
    assert.ok((await realpath(join(bundle, "node_modules/@example/demo"))).startsWith(`${bundle}/`));
    assert.equal(await readFile(join(bundle, "server.mjs"), "utf8"), "export const example = 1;\n");
    if (architecture === "lc") assert.equal(await readFile(join(bundle, "publisher.mjs"), "utf8"), "export const publisher = 1;\n");
  });
}
