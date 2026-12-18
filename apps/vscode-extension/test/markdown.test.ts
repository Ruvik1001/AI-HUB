import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { XSS_FIXTURES, renderMarkdown } from "../src/markdown";

describe("renderMarkdown", () => {
  it("renders headings lists and code", () => {
    const html = renderMarkdown("# Title\n\n- a\n- b\n\n```ts\nconst x = 1\n```\n");
    assert.match(html, /<h1>/);
    assert.match(html, /<ul>/);
    assert.match(html, /code-block/);
    assert.match(html, /x = 1/);
    assert.match(html, /tok-kw/);
  });

  it("blocks XSS fixtures", () => {
    for (const fx of XSS_FIXTURES) {
      const html = renderMarkdown(fx.in);
      assert.ok(
        !html.toLowerCase().includes(fx.mustNotContain.toLowerCase()),
        `leaked ${fx.mustNotContain} from ${fx.in}`
      );
    }
  });

  it("sanitizes javascript links", () => {
    const html = renderMarkdown("[x](javascript:alert(1))");
    assert.ok(!html.includes("javascript:"));
  });
});
