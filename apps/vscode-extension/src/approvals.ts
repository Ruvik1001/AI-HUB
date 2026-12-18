/** User-facing confirmation for high-risk local operations — never bypassed by model tool calls. */

import * as vscode from "vscode";

export type ApprovalRequest = {
  title: string;
  detail: string;
  /** Exact argv or operation id shown to the user */
  operation: string;
  scope: string;
  risk: "medium" | "high";
};

/**
 * Modal approval. Returns false on dismiss / Deny.
 * Model tool calls must go through this for high-risk ops — no silent path.
 */
export async function confirmLocalOperation(req: ApprovalRequest): Promise<boolean> {
  const pick = await vscode.window.showWarningMessage(
    `${req.title}\n\n${req.detail}\n\nOperation: ${req.operation}\nScope: ${req.scope}\nRisk: ${req.risk}`,
    { modal: true },
    "Allow once",
    "Deny"
  );
  return pick === "Allow once";
}

export async function confirmInteractiveTerminal(command: string, cwd: string): Promise<boolean> {
  return confirmLocalOperation({
    title: "Interactive terminal (opt-in)",
    detail:
      "This runs a free-form shell command on your machine. Prefer typed operations (git/test/build) when possible.",
    operation: command.slice(0, 500),
    scope: cwd,
    risk: "high",
  });
}
