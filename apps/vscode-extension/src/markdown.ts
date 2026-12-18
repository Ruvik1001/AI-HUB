/**
 * Safe Markdown → HTML for assistant messages.
 * No raw HTML passthrough; no javascript: links.
 */

const ALLOWED_SCHEME = /^(https?:|mailto:)$/i;

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function safeHref(href: string): string | null {
  const h = (href || "").trim();
  if (!h) return null;
  if (/^javascript:/i.test(h) || /^data:/i.test(h) || /^vbscript:/i.test(h)) return null;
  if (h.startsWith("#") || h.startsWith("/")) return escapeHtml(h);
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(h);
  if (m && !ALLOWED_SCHEME.test(m[1] + ":")) return null;
  return escapeHtml(h);
}

/** Detect workspace file refs like `path/to/file.ts:12` or `src/foo.ts`. */
export function parseFileRef(line: string): { path: string; line?: number } | null {
  const m = /(?:^|[\s(`])([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+)(?::(\d+))?/.exec(line);
  if (!m) return null;
  return { path: m[1], line: m[2] ? Number(m[2]) : undefined };
}

export function renderMarkdown(src: string): string {
  const text = src || "";
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const out: string[] = [];
  let i = 0;
  let inCode = false;
  let codeLang = "";
  let codeBuf: string[] = [];
  let inList = false;
  let listOrdered = false;

  const closeList = () => {
    if (inList) {
      out.push(listOrdered ? "</ol>" : "</ul>");
      inList = false;
    }
  };

  const flushCode = () => {
    const lang = escapeHtml(codeLang || "text");
    const code = highlightCode(codeBuf.join("\n"), codeLang || "text");
    out.push(
      `<div class="code-block" data-lang="${lang}">` +
        `<div class="code-head"><span>${lang}</span>` +
        `<button type="button" class="copy-btn" data-copy="1">Copy</button></div>` +
        `<pre><code class="lang-${lang}">${code}</code></pre></div>`
    );
    codeBuf = [];
    codeLang = "";
  };

  while (i < lines.length) {
    const line = lines[i];

    if (line.startsWith("```")) {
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

    // table
    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      /^\s*\|?\s*[-:]+/.test(lines[i + 1] || "")
    ) {
      closeList();
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes("|")) {
        const cells = lines[i]
          .split("|")
          .map((c) => c.trim())
          .filter((_, idx, arr) => !(idx === 0 && arr[0] === "") && !(idx === arr.length - 1 && arr[arr.length - 1] === ""));
        if (!/^\s*[-:\s|]+$/.test(lines[i])) rows.push(cells);
        i++;
        if (i < lines.length && /^\s*\|?\s*[-:| ]+\s*$/.test(lines[i])) {
          i++; // skip separator
        } else if (!lines[i]?.includes("|")) break;
      }
      if (rows.length) {
        out.push("<table>");
        rows.forEach((r, ri) => {
          const tag = ri === 0 ? "th" : "td";
          out.push(
            "<tr>" +
              r.map((c) => `<${tag}>${inlineFormat(c)}</${tag}>`).join("") +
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
      out.push(`<h${level}>${inlineFormat(heading[2])}</h${level}>`);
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
      out.push(`<li>${inlineFormat((ul ? ul[1] : ol![2]) || "")}</li>`);
      i++;
      continue;
    }
    closeList();

    if (!line.trim()) {
      out.push("");
      i++;
      continue;
    }

    out.push(`<p>${inlineFormat(line)}</p>`);
    i++;
  }
  closeList();
  if (inCode) flushCode();
  return out.join("\n");
}

/** Minimal keyword highlighting — no remote styles/scripts. */
export function highlightCode(src: string, lang: string): string {
  const escaped = escapeHtml(src);
  const l = (lang || "").toLowerCase();
  if (!l || l === "text" || l === "plain") return escaped;
  const kw =
    /^(ts|tsx|js|jsx|typescript|javascript)$/.test(l)
      ? /\b(const|let|var|function|return|import|export|from|class|extends|async|await|if|else|for|while|try|catch|throw|new|typeof|interface|type)\b/g
      : /^(py|python)$/.test(l)
        ? /\b(def|class|return|import|from|as|if|elif|else|for|while|try|except|raise|with|async|await|True|False|None)\b/g
        : /^(json)$/.test(l)
          ? /\b(true|false|null)\b/g
          : null;
  if (!kw) return escaped;
  return escaped.replace(kw, '<span class="tok-kw">$1</span>');
}

function inlineFormat(s: string): string {
  let t = escapeHtml(s);
  // code
  t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
  // bold / italic
  t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  t = t.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  // links [text](url)
  t = t.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_m, label, href) => {
    const safe = safeHref(String(href));
    if (!safe) return escapeHtml(label);
    return `<a href="${safe}" data-external="1">${escapeHtml(label)}</a>`;
  });
  // bare https
  t = t.replace(/\b(https?:\/\/[^\s<]+)/g, (url) => {
    const safe = safeHref(url);
    if (!safe) return url;
    return `<a href="${safe}" data-external="1">${safe}</a>`;
  });
  // file:line hints
  t = t.replace(
    /\b([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+)(?::(\d+))?\b/g,
    (full, p, ln) => {
      if (full.includes("://")) return full;
      const lineAttr = ln ? ` data-line="${escapeHtml(ln)}"` : "";
      return `<a href="#" class="file-ref" data-path="${escapeHtml(p)}"${lineAttr}>${escapeHtml(full)}</a>`;
    }
  );
  return t;
}

/** XSS fixtures helpers for tests */
export const XSS_FIXTURES: Array<{ in: string; mustNotContain: string }> = [
  { in: "<script>alert(1)</script>", mustNotContain: "<script>" },
  { in: "[x](javascript:alert(1))", mustNotContain: "javascript:" },
  { in: "<img src=x onerror=alert(1)>", mustNotContain: "<img" },
  { in: "```\n</code><script>alert(1)</script>\n```", mustNotContain: "<script>" },
];
