/**
 * Scrubbed environment for local child processes — deny-by-default secrets.
 * Never inherit full process.env into typed ops or shell.
 */

const PASS_THROUGH = new Set(
  [
    "PATH",
    "PATHEXT",
    "SystemRoot",
    "SYSTEMROOT",
    "WINDIR",
    "ComSpec",
    "COMSPEC",
    "TEMP",
    "TMP",
    "TMPDIR",
    "HOME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "USERNAME",
    "USER",
    "LOGNAME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TERM",
    "COLORTERM",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
    "OS",
    "HOMEBREW_PREFIX",
    "VIRTUAL_ENV",
    "CONDA_PREFIX",
    "NODE_OPTIONS", // stripped below if dangerous — allow empty
  ].map((k) => k.toUpperCase())
);

const DENY_SUBSTR = [
  "TOKEN",
  "SECRET",
  "PASSWORD",
  "PASSWD",
  "API_KEY",
  "APIKEY",
  "ACCESS_KEY",
  "PRIVATE_KEY",
  "CREDENTIAL",
  "AUTHORIZATION",
  "AUTH_",
  "JWT",
  "OPENAI",
  "ANTHROPIC",
  "AZURE_",
  "AWS_",
  "GCP_",
  "GOOGLE_APPLICATION",
  "SSH_",
  "GPG_",
  "NPM_TOKEN",
  "GH_TOKEN",
  "GITHUB_TOKEN",
  "CI_JOB_TOKEN",
  "SIGNING",
  "KEYRING",
  "DATABASE_URL",
  "REDIS_URL",
  "CONNECTION_STRING",
];

export function isDeniedEnvKey(key: string): boolean {
  const k = key.toUpperCase();
  if (DENY_SUBSTR.some((d) => k.includes(d))) return true;
  if (k.startsWith("AIHUB_") && k.includes("SECRET")) return true;
  return false;
}

export function scrubEnv(extra?: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {
    LANG: process.env.LANG || "C.UTF-8",
    LC_ALL: process.env.LC_ALL || "C.UTF-8",
  };
  for (const [k, v] of Object.entries(process.env)) {
    if (v == null) continue;
    const ku = k.toUpperCase();
    if (isDeniedEnvKey(k)) continue;
    if (!PASS_THROUGH.has(ku)) continue;
    if (ku === "NODE_OPTIONS" && /(-r|--require|inspect)/i.test(v)) continue;
    out[k] = v;
  }
  if (extra) {
    for (const [k, v] of Object.entries(extra)) {
      if (isDeniedEnvKey(k)) continue;
      out[k] = v;
    }
  }
  return out;
}

/** Test helper: assert secrets never appear in scrubbed env. */
export function scrubbedEnvLeaks(secretKeys: string[]): string[] {
  const env = scrubEnv();
  return secretKeys.filter((k) => k in env || Object.keys(env).some((x) => x.toUpperCase() === k.toUpperCase()));
}
