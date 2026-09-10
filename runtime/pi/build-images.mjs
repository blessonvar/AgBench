/** Build Agent and MCP images from architecture declarations, stopping on the first failure. */
import { readdir, readFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parse } from "yaml";

/**
 * Read architecture declarations under root and generate deduplicated Docker build commands.
 * @param {string} root AgBench project root.
 * @returns {Promise<string[][]>} Docker arguments; throws Error for missing declarations or conflicting image build paths.
 */
export async function imageBuildCommands(root) {
  const images = new Map();
  for (const entry of (await readdir(resolve(root, "agents"), { withFileTypes: true })).sort((a,b) => a.name.localeCompare(b.name))) {
    if (!entry.isDirectory()) continue;
    const directory = resolve(root, "agents", entry.name);
    let source;
    try { source = await readFile(resolve(directory, "agent.yaml"), "utf8"); }
    catch (error) { if (error.code === "ENOENT") continue; throw error; }
    const agent = parse(source);
    const candidates = [
      [agent.runtime?.image, resolve(root, "runtime/pi/Dockerfile")],
      [agent.mcp?.image, resolve(directory, "mcp/Dockerfile")],
    ];
    for (const [image, dockerfile] of candidates) {
      if (typeof image !== "string" || !image) throw new Error(`Missing image in ${directory}/agent.yaml`);
      const previous = images.get(image);
      if (previous && previous !== dockerfile) throw new Error(`Conflicting Dockerfiles for ${image}`);
      images.set(image, dockerfile);
    }
  }
  return Array.from(images, ([image, dockerfile]) => ["build", "--file", dockerfile, "--tag", image, root]);
}

/** Build the images declared by this project; --dry-run prints commands without executing them. */
export async function main() {
  const root = fileURLToPath(new URL("../../", import.meta.url));
  if (process.argv.slice(2).some(arg => arg !== "--dry-run")) throw new Error("Usage: build-images.mjs [--dry-run]");
  for (const args of await imageBuildCommands(root)) {
    process.stdout.write(`docker ${args.map(arg => JSON.stringify(arg)).join(" ")}\n`);
    if (process.argv.includes("--dry-run")) continue;
    const result = spawnSync("docker", args, { cwd: root, stdio: "inherit" });
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error(`docker build failed (${result.status ?? result.signal})`);
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) await main();
