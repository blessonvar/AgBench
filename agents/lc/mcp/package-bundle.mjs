/** Copy the frozen install dependency closure without triggering a second resolution through deploy. */
import { cp, mkdir, readFile, realpath, symlink } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const source = dirname(fileURLToPath(import.meta.url));
const projectModules = resolve(source, "../../../node_modules");
const destination = process.argv[2];
if (!destination || !isAbsolute(destination)) throw new Error("Usage: package-bundle.mjs /absolute/bundle/path");
const manifest = JSON.parse(await readFile(join(source, "package.json"), "utf8"));
await mkdir(join(destination, "node_modules"), { recursive: true });
await cp(join(projectModules, ".pnpm"), join(destination, "node_modules/.pnpm"), { recursive: true, verbatimSymlinks: true });
for (const name of Object.keys(manifest.dependencies)) {
  const installed = await realpath(join(source, "node_modules", name));
  const subpath = relative(projectModules, installed);
  if (subpath.startsWith("..") || isAbsolute(subpath)) throw new Error(`Dependency outside frozen install: ${name}`);
  const link = join(destination, "node_modules", name);
  await mkdir(dirname(link), { recursive: true });
  await symlink(relative(dirname(link), join(destination, "node_modules", subpath)), link);
}
for (const file of [...manifest.files, "package.json"]) await cp(join(source, file), join(destination, file));
