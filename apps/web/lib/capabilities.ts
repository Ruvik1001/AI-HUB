import { api } from "./api";

export type FeatureCap = {
  status: string;
  label: string;
  detail?: string;
};

export type Capabilities = {
  version: string;
  features: Record<string, FeatureCap>;
  runtime?: {
    redis?: string;
    llm_mock?: boolean;
    sandbox_enabled?: boolean;
    providers_configured?: number;
  };
  llm_mock?: boolean;
};

export async function fetchCapabilities(): Promise<Capabilities> {
  return api<Capabilities>("/api/v1/product/capabilities");
}

/** Truthful badge status — never upgrade unavailable → ready. */
export function featureStatus(
  caps: Capabilities | null | undefined,
  key: string,
  fallback = "unavailable"
): string {
  return caps?.features?.[key]?.status || fallback;
}

export function featureDetail(caps: Capabilities | null | undefined, key: string): string {
  return caps?.features?.[key]?.detail || "";
}

export function needsSetup(caps: Capabilities | null | undefined): boolean {
  if (!caps?.features) return true;
  const chat = caps.features.chat?.status;
  const models = caps.features.models?.status;
  return chat === "config_required" || models === "config_required";
}
