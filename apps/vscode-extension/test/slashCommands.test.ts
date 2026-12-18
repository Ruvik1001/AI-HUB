import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { handleSlash, type SlashHost } from "../src/slashCommands";

function mockHost(): SlashHost & { posts: Record<string, unknown>[]; calls: string[] } {
  const posts: Record<string, unknown>[] = [];
  const calls: string[] = [];
  return {
    posts,
    calls,
    post: (p) => posts.push(p),
    api: async () => [],
    prefsSummary: () => "prefs",
    refreshChats: async () => {
      calls.push("refreshChats");
    },
    newChat: async (t) => {
      calls.push(`newChat:${t || ""}`);
    },
    renameChat: async (t) => {
      calls.push(`rename:${t}`);
    },
    deliverToDevice: async (t) => {
      calls.push(`deliver:${t}`);
    },
    inviteUser: async () => {
      calls.push("invite");
    },
    issueLinkCode: async () => {
      calls.push("link");
    },
    issueTokens: async () => {
      calls.push("tokens");
    },
    deleteChat: async () => {
      calls.push("delete");
    },
    showContext: async () => {
      calls.push("context");
    },
    showUsage: async () => {
      calls.push("usage");
    },
    operator: async (a) => {
      calls.push(`op:${a}`);
    },
    startBridge: () => {
      calls.push("bridge");
    },
  };
}

describe("handleSlash", () => {
  it("help posts showHelp + system text", async () => {
    const h = mockHost();
    await handleSlash(h, "help", "");
    assert.ok(h.posts.some((p) => p.type === "showHelp"));
    assert.ok(h.posts.some((p) => p.type === "system"));
  });

  it("new delegates with title", async () => {
    const h = mockHost();
    await handleSlash(h, "new", "My chat");
    assert.deepEqual(h.calls, ["newChat:My chat"]);
  });

  it("unknown command posts system hint", async () => {
    const h = mockHost();
    await handleSlash(h, "nope", "");
    assert.ok(String(h.posts[0]?.text || "").includes("Неизвестная"));
  });
});
