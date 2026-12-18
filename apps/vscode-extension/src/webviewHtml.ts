import * as vscode from "vscode";

/** Build webview HTML shell with CSP nonce + external CSS/JS (no inline script body). */
export function buildWebviewHtml(
  webview: vscode.Webview,
  extensionUri: vscode.Uri
): string {
  const nonce = `${Date.now()}${Math.random().toString(36).slice(2)}`;
  const styleUri = webview.asWebviewUri(
    vscode.Uri.joinPath(extensionUri, "media", "webview", "panel.css")
  );
  const scriptUri = webview.asWebviewUri(
    vscode.Uri.joinPath(extensionUri, "media", "webview", "panel.js")
  );
  const csp = [
    `default-src 'none'`,
    `img-src ${webview.cspSource} data:`,
    `style-src ${webview.cspSource}`,
    `script-src 'nonce-${nonce}'`,
    `font-src ${webview.cspSource}`,
  ].join("; ");

  return `<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="${csp}" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AI Hub</title>
<link rel="stylesheet" href="${styleUri}" />
</head>
<body>
<div id="app">
  <div id="banner" class="banner" role="status" aria-live="polite"></div>
  <div class="toolbar" role="toolbar" aria-label="Chat controls">
    <button class="ghost" id="btnChats" title="Чаты" aria-label="Список чатов">Чаты</button>
    <button id="btnNew" title="Новый" aria-label="Новый чат">+</button>
    <select id="mode" title="Mode" aria-label="Session mode">
      <option value="ask">ask</option>
      <option value="plan">plan</option>
      <option value="agent">agent</option>
      <option value="debug">debug</option>
      <option value="multitask">multitask</option>
    </select>
    <select id="model" title="Model" aria-label="Model preference">
      <option value="auto">auto</option>
      <option value="nano">nano</option>
      <option value="cheap">cheap</option>
      <option value="standard">standard</option>
      <option value="strong">strong</option>
    </select>
    <select id="think" title="Think" aria-label="Thinking level" class="secondary-ctl">
      <option value="auto">think</option>
      <option value="minimal">minimal</option>
      <option value="low">low</option>
      <option value="medium">medium</option>
      <option value="high">high</option>
    </select>
    <select id="agent" title="Agent" aria-label="Agent selection">
      <option value="">agent: auto</option>
    </select>
    <button class="ghost" id="btnMore" title="More" aria-label="More actions" aria-expanded="false" aria-controls="moreMenu">⋯</button>
    <div id="moreMenu" class="more-menu" role="menu" hidden>
      <button type="button" role="menuitem" id="btnUsage">Usage</button>
      <button type="button" role="menuitem" id="btnOp">Operator</button>
      <button type="button" role="menuitem" id="btnRename">Rename</button>
      <button type="button" role="menuitem" id="btnArchive">Archive</button>
      <button type="button" role="menuitem" id="btnDelete">Delete</button>
      <button type="button" role="menuitem" id="btnContext">Privacy / context</button>
      <button type="button" role="menuitem" id="btnBridge">PC bridge</button>
      <button type="button" role="menuitem" id="btnAttach">Attach selection</button>
      <button type="button" role="menuitem" id="btnRefresh">Refresh</button>
      <button type="button" role="menuitem" id="btnHelp">Help</button>
    </div>
  </div>
  <div id="help" aria-label="Help">
    <b>Команды панели</b> (и slash в поле ввода)<br/>
    /chats — список (★ = sticky, общий с TG)<br/>
    /new Название — новый чат с именем<br/>
    /rename имя · /delete · archive — управление чатом<br/>
    /context — privacy preview + заполненность<br/>
    /send текст — на это устройство<br/>
    /invite · /linkcode [email] · /token email<br/>
    /usage · /prefs · /operator · /bridge · /help
  </div>
  <div class="body">
    <aside id="chats" aria-label="Conversations"></aside>
    <div class="main">
      <div id="title">AI Hub</div>
      <div id="msgs" role="log" aria-live="polite" aria-relevant="additions"></div>
      <div class="composer">
        <div id="attachChip" class="attach-chip" hidden role="status"></div>
        <label class="hint" for="input">Сообщение</label>
        <textarea id="input" placeholder="Сообщение…  /chats  /new  /help" aria-label="Message input"></textarea>
        <div class="row">
          <button id="btnSend">Отправить</button>
          <button id="btnStop" class="ghost" style="display:none" title="Прервать" aria-label="Stop">⏹ Стоп</button>
          <button id="btnRetry" class="ghost" style="display:none" title="Повторить" aria-label="Retry">↻ Retry</button>
          <span class="hint">Enter — отправить · Shift+Enter — строка</span>
        </div>
        <div id="status" role="status"></div>
      </div>
    </div>
  </div>
</div>
<script nonce="${nonce}" src="${scriptUri}"></script>
</body>
</html>`;
}
