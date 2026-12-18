import * as vscode from "vscode";
import { token } from "./api";
import { extensionVersion } from "./version";

let item: vscode.StatusBarItem | undefined;

export function initStatusBar(context: vscode.ExtensionContext): vscode.StatusBarItem {
  item = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  item.command = "aihub.startBridge";
  item.tooltip = "AI Hub bridge / auth";
  context.subscriptions.push(item);
  setAuthStatus(!!token());
  item.show();
  return item;
}

export function setAuthStatus(ok: boolean, detail?: string) {
  if (!item) return;
  const ver = extensionVersion();
  if (!ok) {
    item.text = "$(debug-disconnect) AI Hub";
    item.backgroundColor = new vscode.ThemeColor("statusBarItem.warningBackground");
    item.tooltip = detail || "Not signed in — click to Login";
    item.command = "aihub.login";
    return;
  }
  item.backgroundColor = undefined;
  item.text = `$(cloud) AI Hub ${ver}`;
  item.tooltip = detail || "Signed in · click for bridge";
  item.command = "aihub.startBridge";
}

export function setBridgeStatus(online: boolean, detail?: string) {
  if (!item) return;
  const ver = extensionVersion();
  if (!token()) {
    setAuthStatus(false);
    return;
  }
  item.text = online
    ? `$(cloud) AI Hub ${ver}`
    : `$(cloud-offline) AI Hub ${ver}`;
  item.tooltip = online
    ? `Bridge OK · ${detail || ""}`
    : `Bridge issue · ${detail || "offline"}`;
}
