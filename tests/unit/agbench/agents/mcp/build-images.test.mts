import assert from "node:assert/strict";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { imageBuildCommands } from "../../../../../runtime/pi/build-images.mjs";

test("image builds discover new architectures and deduplicate the agent image", async t => {
  const root = await mkdtemp(join(tmpdir(), "agbench-image-build-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  for (const architecture of ["custom-a", "custom-b"]) {
    const directory = join(root, "agents", architecture);
    await mkdir(directory, { recursive: true });
    await writeFile(join(directory, "agent.yaml"), `runtime:\n  image: example/agent:dev\nmcp:\n  image: example/${architecture}:dev\n`);
  }
  await mkdir(join(root, "agents", "notes"));
  const builds = await imageBuildCommands(root);
  assert.equal(builds.length, 3);
  assert.deepEqual(builds.map(args => args[4]), ["example/agent:dev", "example/custom-a:dev", "example/custom-b:dev"]);
  assert.equal(builds[2][2], join(root, "agents/custom-b/mcp/Dockerfile"));
});

test("conflicting MCP Dockerfiles cannot silently overwrite an image", async t => {
  const root = await mkdtemp(join(tmpdir(), "agbench-image-conflict-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  for (const architecture of ["a", "b"]) {
    const directory = join(root, "agents", architecture);
    await mkdir(directory, { recursive: true });
    await writeFile(join(directory, "agent.yaml"), "runtime:\n  image: example/agent:dev\nmcp:\n  image: example/shared:dev\n");
  }
  await assert.rejects(imageBuildCommands(root), /Conflicting Dockerfiles/);
});
