/** Argv-only process runner with scrubbed env, timeout, output cap, cancel. */

import { spawn, type ChildProcess } from "child_process";
import { scrubEnv } from "./envScrub";

export type ExecResult = {
  ok: boolean;
  stdout: string;
  stderr: string;
  exit_code: number | null;
  signal: string | null;
  truncated: boolean;
  timed_out: boolean;
  cancelled: boolean;
  argv: string[];
  file: string;
  duration_ms: number;
};

export type ExecOpts = {
  cwd: string;
  timeoutMs: number;
  maxOutputBytes?: number;
  envExtra?: Record<string, string>;
  abortSignal?: AbortSignal;
};

const DEFAULT_MAX = 1_500_000;

export function runArgv(
  file: string,
  argv: string[],
  opts: ExecOpts
): Promise<ExecResult> {
  const maxBytes = opts.maxOutputBytes ?? DEFAULT_MAX;
  const started = Date.now();
  const fullArgv = [file, ...argv];

  return new Promise((resolve) => {
    let stdout = Buffer.alloc(0);
    let stderr = Buffer.alloc(0);
    let truncated = false;
    let timedOut = false;
    let cancelled = false;
    let settled = false;

    const child: ChildProcess = spawn(file, argv, {
      cwd: opts.cwd,
      env: scrubEnv(opts.envExtra),
      windowsHide: true,
      shell: false,
    });

    const finish = (partial: Partial<ExecResult>) => {
      if (settled) return;
      settled = true;
      resolve({
        ok: (partial.exit_code ?? 1) === 0 && !timedOut && !cancelled,
        stdout: stdout.toString("utf8"),
        stderr: stderr.toString("utf8"),
        exit_code: partial.exit_code ?? null,
        signal: partial.signal ?? null,
        truncated,
        timed_out: timedOut,
        cancelled,
        argv: fullArgv,
        file,
        duration_ms: Date.now() - started,
      });
    };

    const append = (which: "out" | "err", chunk: Buffer) => {
      const cur = which === "out" ? stdout : stderr;
      if (cur.length >= maxBytes) {
        truncated = true;
        return;
      }
      const take = chunk.subarray(0, Math.max(0, maxBytes - cur.length));
      if (take.length < chunk.length) truncated = true;
      if (which === "out") stdout = Buffer.concat([stdout, take]);
      else stderr = Buffer.concat([stderr, take]);
    };

    child.stdout?.on("data", (c: Buffer) => append("out", c));
    child.stderr?.on("data", (c: Buffer) => append("err", c));

    const timer = setTimeout(() => {
      timedOut = true;
      killTree(child);
    }, Math.max(1000, opts.timeoutMs));

    const onAbort = () => {
      cancelled = true;
      killTree(child);
    };
    if (opts.abortSignal) {
      if (opts.abortSignal.aborted) onAbort();
      else opts.abortSignal.addEventListener("abort", onAbort, { once: true });
    }

    child.on("error", (err) => {
      clearTimeout(timer);
      stderr = Buffer.concat([stderr, Buffer.from(String(err.message || err))]);
      finish({ exit_code: 127, signal: null });
    });

    child.on("close", (code, signal) => {
      clearTimeout(timer);
      finish({ exit_code: code, signal: signal || null });
    });
  });
}

function killTree(child: ChildProcess): void {
  if (!child.pid) return;
  try {
    if (process.platform === "win32") {
      spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
        windowsHide: true,
        stdio: "ignore",
      });
    } else {
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch {
        child.kill("SIGKILL");
      }
    }
  } catch {
    try {
      child.kill("SIGKILL");
    } catch {
      /* ignore */
    }
  }
}
