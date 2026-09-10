/** Publish Cloud proposals in task-local storage without granting arbitrary writes. */
import { createHash } from "node:crypto";
import { constants } from "node:fs";
import { mkdtemp, open, realpath, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { isAbsolute, join, relative } from "node:path";

const SAFE_NAME = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;

/**
 * Create the LC internal publisher. Files outlive the MCP connection and remain until task cleanup.
 * @param {string} workspaceRoot Task working directory, excluded from publication storage.
 * @returns {object} MCP-compatible tool; execute rejects invalid input, unsafe storage and I/O failures.
 */
export function createArtifactPublisher(workspaceRoot) {
  return {
    name: "publish_help_artifacts",
    description: "Internal LC artifact publication. Store proposal files in task-local temporary storage; never select or overwrite task output paths.",
    parameters: {
      type: "object", additionalProperties: false, required: ["files"],
      properties: {
        files: {
          type: "array", minItems: 1,
          items: {
            type: "object", additionalProperties: false, required: ["name", "content"],
            properties: {
              name: { type: "string", minLength: 1, pattern: SAFE_NAME.source },
              content: { type: "string" },
            },
          },
        },
      },
    },
    async execute(_toolCallId, args, signal) {
      const files = validateFiles(args);
      signal?.throwIfAborted();
      const [storageRoot, workspace] = await Promise.all([realpath(tmpdir()), realpath(workspaceRoot)]);
      if ([workspace, "/tests", "/logs"].some(root => isWithin(root, storageRoot))) {
        throw new Error("Artifact storage must be outside the task workspace and reserved verifier directories");
      }
      const directory = await mkdtemp(join(storageRoot, "agbench-lc-help-"));
      try {
        const artifacts = [];
        for (const { name, content } of files) {
          signal?.throwIfAborted();
          const path = join(directory, name);
          const file = await open(path, constants.O_WRONLY | constants.O_CREAT | constants.O_EXCL | constants.O_NOFOLLOW, 0o600);
          try { await file.writeFile(content); }
          finally { await file.close(); }
          artifacts.push({ path, name, bytes: content.length, sha256: createHash("sha256").update(content).digest("hex") });
        }
        signal?.throwIfAborted();
        return { content: [{ type: "text", text: JSON.stringify({ artifacts }) }] };
      } catch (error) {
        await rm(directory, { recursive: true, force: true });
        throw error;
      }
    },
  };
}

function isWithin(root, target) {
  const path = relative(root, target);
  return path === "" || (path !== ".." && !path.startsWith("../") && !isAbsolute(path));
}

function validateFiles(args) {
  if (!args || typeof args !== "object" || Array.isArray(args) || Object.keys(args).some(key => key !== "files")) {
    throw new Error("Expected an object containing only files");
  }
  if (!Array.isArray(args.files) || args.files.length < 1) {
    throw new Error("Expected at least one artifact file");
  }
  const names = new Set();
  return args.files.map(file => {
    if (!file || typeof file !== "object" || Array.isArray(file) || Object.keys(file).some(key => key !== "name" && key !== "content")) {
      throw new Error("Each artifact must contain only name and content");
    }
    if (typeof file.name !== "string" || !SAFE_NAME.test(file.name)) {
      throw new Error("Artifact name must be a safe ASCII basename with a leading letter or digit");
    }
    if (names.has(file.name)) throw new Error(`Duplicate artifact name: ${file.name}`);
    names.add(file.name);
    if (typeof file.content !== "string" || !file.content.isWellFormed()) {
      throw new Error("Artifact content must be well-formed UTF-8 text");
    }
    const content = Buffer.from(file.content, "utf8");
    return { name: file.name, content };
  });
}
