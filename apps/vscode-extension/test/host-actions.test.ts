import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { parseInbound, sanitizeOutboundText } from "../src/messages";
import { highlightCode, renderMarkdown } from "../src/markdown";

describe("host action contracts", () => {
  it("accepts setAgent / attach / clearAttachment", () => {
    assert.equal((parseInbound({ type: "setAgent", id: "fastapi" }) as any).type, "setAgent");
    assert.equal((parseInbound({ type: "attachFile" }) as any).type, "attachFile");
    assert.equal((parseInbound({ type: "clearAttachment" }) as any).type, "clearAttachment");
  });

  it("rejects secrets in inbound", () => {
    const bad = parseInbound({ type: "send", text: "hi", password: "x" });
    assert.ok("error" in bad);
  });

  it("strips tokens before outbound", () => {
    const s = sanitizeOutboundText('Bearer abc.def.ghi password=secret access_token=xyz');
    assert.ok(!s.includes("abc.def.ghi"));
    assert.ok(!s.includes("secret"));
    assert.ok(!s.includes("xyz"));
  });
});

describe("syntax highlight helper", () => {
  it("highlights keywords without injecting HTML from source", () => {
    const html = highlightCode('const x = 1; <script>', "ts");
    assert.ok(html.includes('class="tok-kw"'));
    assert.ok(html.includes("&lt;script&gt;"));
    assert.ok(!html.includes("<script>"));
  });

  it("keeps tables and code in markdown snapshot shape", () => {
    const html = renderMarkdown(
      "| a | b |\n| - | - |\n| 1 | 2 |\n\n```ts\nconst n = 1\n```\n"
    );
    assert.match(html, /<table>/);
    assert.match(html, /tok-kw/);
  });
});
