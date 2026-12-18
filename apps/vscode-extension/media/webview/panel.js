/* AI Hub chat webview — no tokens; host validates messages. */
(function () {
  const vscode = acquireVsCodeApi();
  const msgs = document.getElementById("msgs");
  const chatsEl = document.getElementById("chats");
  const titleEl = document.getElementById("title");
  const input = document.getElementById("input");
  const statusEl = document.getElementById("status");
  const modeEl = document.getElementById("mode");
  const modelEl = document.getElementById("model");
  const thinkEl = document.getElementById("think");
  const agentEl = document.getElementById("agent");
  const banner = document.getElementById("banner");
  const attachChip = document.getElementById("attachChip");
  const moreMenu = document.getElementById("moreMenu");
  const btnMore = document.getElementById("btnMore");
  let activeId = null;
  let sending = false;
  let lastUserText = "";
  const toolEls = new Map();

  function closeMore() {
    if (!moreMenu || !btnMore) return;
    moreMenu.hidden = true;
    btnMore.setAttribute("aria-expanded", "false");
  }
  function toggleMore() {
    if (!moreMenu || !btnMore) return;
    const open = moreMenu.hidden;
    moreMenu.hidden = !open;
    btnMore.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function safeHref(href) {
    const h = String(href || "").trim();
    if (!h || /^javascript:/i.test(h) || /^data:/i.test(h) || /^vbscript:/i.test(h)) return null;
    if (h.startsWith("#") || h.startsWith("/")) return esc(h);
    const m = /^([a-z][a-z0-9+.-]*):/i.exec(h);
    if (m && !/^(https?|mailto):$/i.test(m[1] + ":")) return null;
    return esc(h);
  }

  function inlineFormat(s) {
    let t = esc(s);
    t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
    t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    t = t.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    t = t.replace(/\[([^\]]+)\]\(([^)]+)\)/g, function (_m, label, href) {
      const safe = safeHref(href);
      if (!safe) return esc(label);
      return '<a href="' + safe + '" data-external="1">' + esc(label) + "</a>";
    });
    t = t.replace(/\b(https?:\/\/[^\s<]+)/g, function (url) {
      const safe = safeHref(url);
      return safe ? '<a href="' + safe + '" data-external="1">' + safe + "</a>" : url;
    });
    t = t.replace(/\b([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+)(?::(\d+))?\b/g, function (full, p, ln) {
      if (full.indexOf("://") >= 0) return full;
      const lineAttr = ln ? ' data-line="' + esc(ln) + '"' : "";
      return (
        '<a href="#" class="file-ref" data-path="' +
        esc(p) +
        '"' +
        lineAttr +
        ">" +
        esc(full) +
        "</a>"
      );
    });
    return t;
  }

  function highlightCode(src, lang) {
    let t = esc(src);
    const l = String(lang || "").toLowerCase();
    let re = null;
    if (/^(ts|tsx|js|jsx|typescript|javascript)$/.test(l)) {
      re =
        /\b(const|let|var|function|return|import|export|from|class|extends|async|await|if|else|for|while|try|catch|throw|new|typeof|interface|type)\b/g;
    } else if (/^(py|python)$/.test(l)) {
      re =
        /\b(def|class|return|import|from|as|if|elif|else|for|while|try|except|raise|with|async|await|True|False|None)\b/g;
    } else if (/^json$/.test(l)) {
      re = /\b(true|false|null)\b/g;
    }
    if (!re) return t;
    return t.replace(re, '<span class="tok-kw">$1</span>');
  }

  function renderMarkdown(src) {
    const lines = String(src || "").replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let i = 0;
    let inCode = false;
    let codeLang = "";
    let codeBuf = [];
    let inList = false;
    let listOrdered = false;
    function closeList() {
      if (inList) {
        out.push(listOrdered ? "</ol>" : "</ul>");
        inList = false;
      }
    }
    function flushCode() {
      out.push(
        '<div class="code-block" data-lang="' +
          esc(codeLang || "text") +
          '"><div class="code-head"><span>' +
          esc(codeLang || "text") +
          '</span><button type="button" class="copy-btn" data-copy="1">Copy</button></div><pre><code>' +
          highlightCode(codeBuf.join("\n"), codeLang || "text") +
          "</code></pre></div>"
      );
      codeBuf = [];
      codeLang = "";
    }
    while (i < lines.length) {
      const line = lines[i];
      if (line.indexOf("```") === 0) {
        if (!inCode) {
          closeList();
          inCode = true;
          codeLang = line.slice(3).trim().slice(0, 32);
          codeBuf = [];
        } else {
          inCode = false;
          flushCode();
        }
        i++;
        continue;
      }
      if (inCode) {
        codeBuf.push(line);
        i++;
        continue;
      }
      if (
        line.indexOf("|") >= 0 &&
        i + 1 < lines.length &&
        /^\s*\|?\s*[-:]+/.test(lines[i + 1] || "")
      ) {
        closeList();
        const rows = [];
        while (i < lines.length && lines[i].indexOf("|") >= 0) {
          if (!/^\s*[-:\s|]+$/.test(lines[i])) {
            const cells = lines[i].split("|").map(function (c) {
              return c.trim();
            });
            if (cells[0] === "") cells.shift();
            if (cells.length && cells[cells.length - 1] === "") cells.pop();
            rows.push(cells);
          }
          i++;
          if (i < lines.length && /^\s*\|?\s*[-:| ]+\s*$/.test(lines[i])) i++;
          else if (!lines[i] || lines[i].indexOf("|") < 0) break;
        }
        if (rows.length) {
          out.push("<table>");
          rows.forEach(function (r, ri) {
            const tag = ri === 0 ? "th" : "td";
            out.push(
              "<tr>" +
                r
                  .map(function (c) {
                    return "<" + tag + ">" + inlineFormat(c) + "</" + tag + ">";
                  })
                  .join("") +
                "</tr>"
            );
          });
          out.push("</table>");
        }
        continue;
      }
      const heading = /^(#{1,4})\s+(.+)$/.exec(line);
      if (heading) {
        closeList();
        const level = heading[1].length;
        out.push("<h" + level + ">" + inlineFormat(heading[2]) + "</h" + level + ">");
        i++;
        continue;
      }
      const ul = /^[-*]\s+(.+)$/.exec(line);
      const ol = /^(\d+)\.\s+(.+)$/.exec(line);
      if (ul || ol) {
        const ordered = !!ol;
        if (!inList || listOrdered !== ordered) {
          closeList();
          inList = true;
          listOrdered = ordered;
          out.push(ordered ? "<ol>" : "<ul>");
        }
        out.push("<li>" + inlineFormat(ul ? ul[1] : ol[2]) + "</li>");
        i++;
        continue;
      }
      closeList();
      if (!line.trim()) {
        out.push("");
        i++;
        continue;
      }
      out.push("<p>" + inlineFormat(line) + "</p>");
      i++;
    }
    closeList();
    if (inCode) flushCode();
    return out.join("\n");
  }

  function setBusyUi(on) {
    sending = !!on;
    const stop = document.getElementById("btnStop");
    const send = document.getElementById("btnSend");
    const retry = document.getElementById("btnRetry");
    if (stop) stop.style.display = on ? "" : "none";
    if (send) send.disabled = !!on;
    if (retry) retry.style.display = on ? "none" : retry.dataset.show === "1" ? "" : "none";
  }

  function setStatus(text, opts) {
    statusEl.textContent = text || "";
    statusEl.className = opts && opts.error ? "err" : "";
    if (opts && opts.busy !== undefined) setBusyUi(!!opts.busy);
  }

  function setBanner(text, isErr) {
    if (!banner) return;
    if (!text) {
      banner.className = "banner";
      banner.textContent = "";
      return;
    }
    banner.textContent = text;
    banner.className = "banner open" + (isErr ? " err" : "");
  }

  function wireMd(root) {
    root.querySelectorAll("a[data-external]").forEach(function (a) {
      a.addEventListener("click", function (e) {
        e.preventDefault();
        vscode.postMessage({ type: "openExternal", url: a.getAttribute("href") || "" });
      });
    });
    root.querySelectorAll("a.file-ref").forEach(function (a) {
      a.addEventListener("click", function (e) {
        e.preventDefault();
        vscode.postMessage({
          type: "openFile",
          path: a.getAttribute("data-path") || "",
          line: a.getAttribute("data-line") || "",
        });
      });
    });
    root.querySelectorAll("button.copy-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const block = btn.closest(".code-block");
        const code = block && block.querySelector("code");
        const text = code ? code.textContent || "" : "";
        navigator.clipboard.writeText(text).then(
          function () {
            btn.textContent = "Copied";
            setTimeout(function () {
              btn.textContent = "Copy";
            }, 1200);
          },
          function () {
            btn.textContent = "Fail";
          }
        );
      });
    });
  }

  function addBubble(role, content, meta, channel, asMarkdown) {
    const div = document.createElement("div");
    div.className = "bubble " + role;
    if (channel) {
      const ch = document.createElement("div");
      ch.className = "chan";
      ch.textContent = channel;
      div.appendChild(ch);
    }
    const body = document.createElement("div");
    if (asMarkdown && role === "assistant") {
      body.className = "md";
      body.innerHTML = renderMarkdown(content || "");
      wireMd(body);
    } else {
      body.textContent = content || "";
    }
    div.appendChild(body);
    if (meta) {
      const m = document.createElement("div");
      m.className = "meta";
      m.textContent = meta;
      div.appendChild(m);
    }
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
  }

  function addTrace(kind, text) {
    const div = document.createElement("div");
    div.className = "bubble trace";
    const tag = document.createElement("div");
    tag.className = "tag";
    tag.textContent = kind === "reasoning" ? "💭 reasoning" : "⚙️ tool";
    div.appendChild(tag);
    const body = document.createElement("div");
    body.textContent = text || "";
    div.appendChild(body);
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
  }

  function upsertTool(m) {
    let el = toolEls.get(m.id);
    if (!el) {
      el = document.createElement("div");
      el.className = "bubble tool";
      el.setAttribute("role", "status");
      toolEls.set(m.id, el);
      msgs.appendChild(el);
    }
    const stateClass =
      m.state === "running" ? "state-run" : m.state === "success" ? "state-ok" : "state-fail";
    const stateLabel =
      m.state === "running" ? "running" : m.state === "success" ? "ok" : "failed";
    const dur =
      m.durationMs != null ? '<span class="dur">' + Math.round(m.durationMs) + "ms</span>" : "";
    el.innerHTML =
      '<div class="tool-row"><strong>' +
      esc(m.name || "tool") +
      '</strong><span class="' +
      stateClass +
      '">' +
      stateLabel +
      "</span>" +
      dur +
      "</div><div>" +
      esc(m.summary || "") +
      "</div>";
    msgs.scrollTop = msgs.scrollHeight;
  }

  let editsEl = null;
  function renderPendingEdits(edits) {
    if (editsEl && editsEl.parentNode) editsEl.parentNode.removeChild(editsEl);
    editsEl = null;
    if (!edits || !edits.length) return;
    const wrap = document.createElement("div");
    wrap.className = "bubble edits";
    editsEl = wrap;
    const title = document.createElement("div");
    title.innerHTML = "<b>Changes</b> · review / rollback";
    wrap.appendChild(title);
    const top = document.createElement("div");
    top.className = "edit-actions";
    const accAll = document.createElement("button");
    accAll.textContent = "Accept all";
    accAll.onclick = function () {
      vscode.postMessage({ type: "acceptAllEdits" });
    };
    const rejAll = document.createElement("button");
    rejAll.className = "ghost";
    rejAll.textContent = "Reject all";
    rejAll.onclick = function () {
      vscode.postMessage({ type: "rejectAllEdits" });
    };
    top.appendChild(accAll);
    top.appendChild(rejAll);
    wrap.appendChild(top);
    edits.forEach(function (e) {
      const det = document.createElement("details");
      det.className = "edit-file";
      det.open = edits.length === 1;
      const sum = document.createElement("summary");
      sum.textContent = (e.created ? "+ " : "± ") + (e.path || e.id);
      det.appendChild(sum);
      const diff = document.createElement("div");
      diff.className = "edit-diff";
      diff.textContent = e.diff || "";
      det.appendChild(diff);
      const acts = document.createElement("div");
      acts.className = "edit-actions";
      const acc = document.createElement("button");
      acc.textContent = "Accept file";
      acc.onclick = function () {
        vscode.postMessage({ type: "acceptEdit", id: e.id });
      };
      const rej = document.createElement("button");
      rej.className = "ghost";
      rej.textContent = "Reject file";
      rej.onclick = function () {
        vscode.postMessage({ type: "rejectEdit", id: e.id });
      };
      const open = document.createElement("button");
      open.className = "ghost";
      open.textContent = "Open";
      open.onclick = function () {
        vscode.postMessage({ type: "openFile", path: e.path || "" });
      };
      acts.appendChild(acc);
      acts.appendChild(rej);
      acts.appendChild(open);
      det.appendChild(acts);
      (e.hunks || []).forEach(function (h) {
        const hk = document.createElement("div");
        hk.className = "hunk";
        const prev = document.createElement("div");
        prev.className = "edit-diff";
        prev.textContent = "hunk #" + h.index + "\n" + (h.preview || "");
        hk.appendChild(prev);
        const ha = document.createElement("div");
        ha.className = "hunk-actions";
        const rh = document.createElement("button");
        rh.className = "ghost";
        rh.textContent = "Reject hunk";
        rh.onclick = function () {
          vscode.postMessage({ type: "rejectHunks", id: e.id, hunks: [h.index] });
        };
        ha.appendChild(rh);
        hk.appendChild(ha);
        det.appendChild(hk);
      });
      wrap.appendChild(det);
    });
    msgs.appendChild(wrap);
    msgs.scrollTop = msgs.scrollHeight;
  }

  function renderSuggestMode(mode, reason, resend) {
    const wrap = document.createElement("div");
    wrap.className = "bubble suggest";
    const t = document.createElement("div");
    t.textContent = "Лучше Mode=" + mode + (reason ? " — " + reason : "");
    wrap.appendChild(t);
    const acts = document.createElement("div");
    acts.className = "suggest-actions";
    const go = document.createElement("button");
    go.textContent = "Переключить в " + mode;
    go.onclick = function () {
      vscode.postMessage({ type: "switchMode", mode: mode, resend: resend || "" });
    };
    const goOnly = document.createElement("button");
    goOnly.className = "ghost";
    goOnly.textContent = "Только сменить";
    goOnly.onclick = function () {
      vscode.postMessage({ type: "switchMode", mode: mode, resend: "" });
    };
    acts.appendChild(go);
    acts.appendChild(goOnly);
    wrap.appendChild(acts);
    msgs.appendChild(wrap);
    msgs.scrollTop = msgs.scrollHeight;
  }

  function clearMsgs() {
    msgs.innerHTML = "";
    editsEl = null;
    toolEls.clear();
  }

  function renderChats(list, active) {
    chatsEl.innerHTML = "";
    (list || []).forEach(function (c) {
      const el = document.createElement("div");
      el.className = "chat-item" + (c.id === active ? " active" : "");
      el.textContent = c.title || c.id;
      el.title = c.id;
      el.setAttribute("role", "button");
      el.tabIndex = 0;
      el.onclick = function () {
        vscode.postMessage({ type: "selectChat", id: c.id });
      };
      el.onkeydown = function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          el.click();
        }
      };
      chatsEl.appendChild(el);
    });
  }

  function syncPrefs(p) {
    if (p.mode) modeEl.value = p.mode;
    if (p.model) modelEl.value = p.model;
    if (p.think) thinkEl.value = p.think;
    if (p.agent !== undefined && agentEl) agentEl.value = p.agent || "";
  }

  function renderAgents(list, selected) {
    if (!agentEl) return;
    const cur = selected || agentEl.value || "";
    agentEl.innerHTML = "";
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = "agent: auto";
    agentEl.appendChild(auto);
    (list || []).forEach(function (a) {
      const opt = document.createElement("option");
      opt.value = a.id;
      opt.textContent = (a.name || a.id).slice(0, 28);
      agentEl.appendChild(opt);
    });
    agentEl.value = cur;
  }

  function renderAttachment(m) {
    if (!attachChip) return;
    if (m.clear || !m.path) {
      attachChip.hidden = true;
      attachChip.innerHTML = "";
      return;
    }
    attachChip.hidden = false;
    attachChip.innerHTML =
      '<span class="path" title="' +
      esc(m.path) +
      '">📎 ' +
      esc(m.path) +
      " · " +
      esc(String(m.chars || 0)) +
      " chars</span>" +
      '<button type="button" id="btnClearAttach" aria-label="Clear attachment">✕</button>';
    const clearBtn = document.getElementById("btnClearAttach");
    if (clearBtn) {
      clearBtn.onclick = function () {
        vscode.postMessage({ type: "clearAttachment" });
      };
    }
  }

  function emitPrefs() {
    vscode.postMessage({
      type: "setPrefs",
      mode: modeEl.value,
      model: modelEl.value,
      think: thinkEl.value,
      agent: agentEl ? agentEl.value : "",
    });
  }

  function send() {
    const text = input.value.trim();
    if (!text || sending) return;
    lastUserText = text;
    input.value = "";
    const retry = document.getElementById("btnRetry");
    if (retry) {
      retry.dataset.show = "1";
      retry.style.display = "";
    }
    vscode.postMessage({ type: "send", text: text });
  }

  document.getElementById("btnSend").onclick = send;
  document.getElementById("btnStop").onclick = function () {
    vscode.postMessage({ type: "abort" });
  };
  document.getElementById("btnRetry").onclick = function () {
    if (!lastUserText || sending) return;
    vscode.postMessage({ type: "send", text: lastUserText });
  };
  document.getElementById("btnNew").onclick = function () {
    closeMore();
    vscode.postMessage({ type: "newChat" });
  };
  function wireMenu(id, fn) {
    const el = document.getElementById(id);
    if (!el) return;
    el.onclick = function () {
      closeMore();
      fn();
    };
  }
  wireMenu("btnRefresh", function () {
    vscode.postMessage({ type: "refresh" });
  });
  wireMenu("btnUsage", function () {
    vscode.postMessage({ type: "usage" });
  });
  wireMenu("btnOp", function () {
    vscode.postMessage({ type: "operator", action: "status" });
  });
  wireMenu("btnRename", function () {
    vscode.postMessage({ type: "rename", title: "" });
  });
  wireMenu("btnDelete", function () {
    vscode.postMessage({ type: "deleteChat" });
  });
  wireMenu("btnArchive", function () {
    vscode.postMessage({ type: "archiveChat" });
  });
  wireMenu("btnContext", function () {
    vscode.postMessage({ type: "context" });
  });
  wireMenu("btnBridge", function () {
    vscode.postMessage({ type: "slash", cmd: "bridge" });
  });
  wireMenu("btnAttach", function () {
    vscode.postMessage({ type: "attachFile" });
  });
  wireMenu("btnHelp", function () {
    document.getElementById("help").classList.toggle("open");
  });
  if (btnMore) {
    btnMore.onclick = function (e) {
      e.stopPropagation();
      toggleMore();
    };
  }
  document.addEventListener("click", function () {
    closeMore();
  });
  if (moreMenu) {
    moreMenu.addEventListener("click", function (e) {
      e.stopPropagation();
    });
  }
  document.getElementById("btnChats").onclick = function () {
    chatsEl.classList.toggle("open");
    if (chatsEl.classList.contains("open")) vscode.postMessage({ type: "slash", cmd: "chats" });
  };
  modeEl.onchange = emitPrefs;
  modelEl.onchange = emitPrefs;
  thinkEl.onchange = emitPrefs;
  if (agentEl) {
    agentEl.onchange = function () {
      vscode.postMessage({ type: "setAgent", id: agentEl.value });
    };
  }
  input.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      closeMore();
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  });

  window.addEventListener("message", function (event) {
    const m = event.data || {};
    switch (m.type) {
      case "prefs":
        syncPrefs(m);
        break;
      case "auth":
        setBanner(m.text || "", !!m.error);
        break;
      case "bridge":
        setBanner(m.text ? "Bridge: " + m.text : "", !!m.error);
        break;
      case "chats":
        activeId = m.activeId;
        renderChats(m.chats, m.activeId);
        break;
      case "showChats":
        chatsEl.classList.add("open");
        break;
      case "conversation":
        activeId = m.id;
        titleEl.textContent = m.title || m.id || "Чат";
        clearMsgs();
        (m.messages || []).forEach(function (x) {
          const role =
            x.role === "user" ? "user" : x.role === "system" ? "system" : "assistant";
          addBubble(role, x.content, "", x.channel || "", role === "assistant");
        });
        break;
      case "conversationTitle":
        titleEl.textContent = m.title || titleEl.textContent;
        break;
      case "showHelp":
        document.getElementById("help").classList.add("open");
        break;
      case "ready":
        titleEl.textContent = m.title || "Новый чат";
        clearMsgs();
        break;
      case "user":
        addBubble("user", m.content);
        break;
      case "assistant":
        addBubble(
          "assistant",
          m.content,
          m.footer || (m.tier ? "tier=" + m.tier : ""),
          "",
          true
        );
        if (m.conversationId) activeId = m.conversationId;
        break;
      case "system":
        addBubble("system", m.text);
        break;
      case "trace":
        addTrace(m.kind || "tool", m.text || "");
        break;
      case "tool":
        upsertTool(m);
        break;
      case "pendingEdits":
        renderPendingEdits(m.edits || []);
        break;
      case "suggestMode":
        renderSuggestMode(m.mode || "", m.reason || "", m.resend || "");
        break;
      case "status":
        setStatus(m.text, { error: m.error, busy: m.busy });
        break;
      case "busy":
        setBusyUi(!!m.busy);
        break;
      case "privacyPreview":
        addBubble("system", m.text || JSON.stringify(m));
        break;
      case "agents":
        renderAgents(m.agents || [], m.selected || "");
        break;
      case "attachment":
        renderAttachment(m);
        break;
    }
  });

  vscode.postMessage({ type: "ready" });
})();
