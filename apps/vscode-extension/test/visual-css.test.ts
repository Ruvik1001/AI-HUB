import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it } from "node:test";

const cssPath = join(__dirname, "..", "..", "media", "webview", "panel.css");

describe("webview theme CSS fixtures", () => {
  const css = readFileSync(cssPath, "utf8");

  it("uses VS Code theme tokens (light/dark/hc via host)", () => {
    for (const token of [
      "--vscode-sideBar-background",
      "--vscode-foreground",
      "--vscode-button-background",
      "--vscode-focusBorder",
      "--vscode-list-activeSelectionBackground",
      "--vscode-textLink-foreground",
      "--vscode-errorForeground",
    ]) {
      assert.ok(css.includes(token), `missing theme token ${token}`);
    }
  });

  it("supports narrow sidebar + reduced motion + forced-colors", () => {
    assert.ok(css.includes("@media (max-width: 320px)"));
    assert.ok(css.includes("prefers-reduced-motion"));
    assert.ok(css.includes("forced-colors"));
  });

  it("keeps attach chip and overflow menu styles", () => {
    assert.ok(css.includes(".attach-chip"));
    assert.ok(css.includes(".more-menu"));
  });
});
