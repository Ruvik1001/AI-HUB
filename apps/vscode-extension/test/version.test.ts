import assert from "node:assert/strict";
import * as fs from "node:fs";
import * as path from "node:path";
import { describe, it } from "node:test";
import { extensionVersion } from "../src/version";

describe("extensionVersion", () => {
  it("matches package.json", () => {
    const root = path.join(__dirname, "..", "..");
    const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
    assert.equal(extensionVersion(root), pkg.version);
  });
});
