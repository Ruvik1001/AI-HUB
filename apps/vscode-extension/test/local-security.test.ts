import assert from "node:assert/strict";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import { describe, it } from "node:test";
import { scrubEnv, scrubbedEnvLeaks, isDeniedEnvKey } from "../src/envScrub";
import { freeformShellAllowed, getOp, catalogPublic, assertSafeArgToken } from "../src/opsCatalog";
import {
  hasDriveTrick,
  isInsideRoot,
  isUncPath,
  resolveInWorkspace,
} from "../src/paths";
import {
  applyStagingFile,
  discardStagingFile,
  listStagedRels,
  workspaceDirtyPreserved,
  writeStaging,
} from "../src/worktree";

describe("path boundary", () => {
  it("blocks UNC", () => {
    assert.equal(isUncPath("\\\\server\\share\\x"), true);
    assert.equal(isUncPath("C:\\foo"), false);
  });

  it("blocks traversal and sensitive names", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "aihub-ws-"));
    try {
      // Use platform separators — backslash is not a path separator on POSIX CI.
      const outside = ["..", "..", "Windows", "System32"].join(path.sep);
      assert.throws(() => resolveInWorkspace(outside, root));
      assert.throws(() => resolveInWorkspace(".env", root));
      assert.throws(() => resolveInWorkspace("secrets/x", root));
      const ok = resolveInWorkspace("src/app.ts", root);
      assert.ok(isInsideRoot(ok, path.resolve(root)));
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });

  it("blocks symlink escape when possible", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "aihub-ws-"));
    const outside = fs.mkdtempSync(path.join(os.tmpdir(), "aihub-out-"));
    try {
      fs.writeFileSync(path.join(outside, "secret.txt"), "leak");
      const link = path.join(root, "escape");
      try {
        // "junction" is Windows-oriented; use dir symlinks on POSIX CI runners
        fs.symlinkSync(outside, link, process.platform === "win32" ? "junction" : "dir");
      } catch {
        // Skip if symlink not permitted
        return;
      }
      assert.throws(() => resolveInWorkspace("escape/secret.txt", root));
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
      fs.rmSync(outside, { recursive: true, force: true });
    }
  });

  it("detects drive tricks on win32", () => {
    if (process.platform !== "win32") return;
    assert.equal(hasDriveTrick("D:\\x", "C:\\proj"), true);
  });
});

describe("env scrub", () => {
  it("denies secret keys", () => {
    assert.equal(isDeniedEnvKey("OPENAI_API_KEY"), true);
    assert.equal(isDeniedEnvKey("AWS_SECRET_ACCESS_KEY"), true);
    assert.equal(isDeniedEnvKey("PATH"), false);
  });

  it("does not leak injected secrets from process.env", () => {
    process.env.OPENAI_API_KEY = "sk-test-leak";
    process.env.GH_TOKEN = "ghp_leak";
    const leaks = scrubbedEnvLeaks(["OPENAI_API_KEY", "GH_TOKEN"]);
    assert.deepEqual(leaks, []);
    const env = scrubEnv();
    assert.ok(!("OPENAI_API_KEY" in env));
    assert.ok(!("GH_TOKEN" in env));
    delete process.env.OPENAI_API_KEY;
    delete process.env.GH_TOKEN;
  });
});

describe("typed ops catalog", () => {
  it("builds argv without shell", () => {
    const op = getOp("git.status");
    assert.ok(op);
    const built = op!.buildArgv({});
    assert.ok(built.file.toLowerCase().includes("git"));
    assert.deepEqual(built.argv.slice(0, 1), ["status"]);
  });

  it("rejects metacharacters in path args", () => {
    assert.throws(() => assertSafeArgToken("a; rm -rf /", "path"));
    const op = getOp("git.diff");
    assert.throws(() => op!.buildArgv({ path: "x|y" }));
  });

  it("production disables freeform shell", () => {
    assert.equal(freeformShellAllowed({ executionProfile: "production", allowTrustedShell: true }), false);
    assert.equal(freeformShellAllowed({ executionProfile: "dev", allowTrustedShell: true }), true);
    assert.equal(freeformShellAllowed({ executionProfile: "dev", allowTrustedShell: false }), false);
  });

  it("exposes public catalog", () => {
    assert.ok(catalogPublic().some((c) => c.id === "test.pytest"));
  });
});

describe("staging worktree", () => {
  it("preserves dirty workspace until apply", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "aihub-st-"));
    try {
      const target = path.join(root, "a.txt");
      fs.writeFileSync(target, "original");
      const staged = writeStaging(root, "a.txt", "agent-change");
      assert.equal(fs.readFileSync(target, "utf8"), "original");
      assert.equal(fs.readFileSync(staged.staging, "utf8"), "agent-change");
      assert.ok(workspaceDirtyPreserved(root, "a.txt"));
      assert.ok(listStagedRels(root).includes("a.txt"));
      applyStagingFile(root, "a.txt");
      assert.equal(fs.readFileSync(target, "utf8"), "agent-change");
      writeStaging(root, "a.txt", "again");
      discardStagingFile(root, "a.txt");
      assert.equal(fs.readFileSync(target, "utf8"), "agent-change");
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });
});
