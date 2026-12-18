import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { parseInbound, sanitizeOutboundText } from "../src/messages";

describe("parseInbound", () => {
  it("accepts known types", () => {
    const r = parseInbound({ type: "send", text: "hi" });
    assert.equal("error" in r, false);
    if (!("error" in r)) assert.equal(r.type, "send");
  });

  it("rejects unknown types", () => {
    const r = parseInbound({ type: "eval" });
    assert.ok("error" in r);
  });

  it("rejects token fields from webview", () => {
    const r = parseInbound({ type: "send", text: "x", access_token: "secret" });
    assert.ok("error" in r);
  });
});

describe("sanitizeOutboundText", () => {
  it("redacts bearer and passwords", () => {
    const s = sanitizeOutboundText("Bearer abc.def password=hunter2 refresh_token=zzz");
    assert.ok(!s.includes("hunter2"));
    assert.ok(!s.includes("zzz"));
    assert.ok(s.includes("***"));
  });
});
