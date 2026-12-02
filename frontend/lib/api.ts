/* eslint-disable @typescript-eslint/no-explicit-any */
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(API + path, {
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      ...init,
    });
  } catch {
    throw new Error("Cannot reach the AgentForge API. Is the backend running on " + API + "?");
  }
  if (!r.ok) {
    let msg: any = r.statusText;
    try {
      const j = await r.json();
      msg = j.detail ?? msg;
    } catch {}
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return r.json();
}

const post = (b: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(b) });

export type ProviderInfo = { provider: string; model: string; simulated: boolean };
export type Settings = ProviderInfo & {
  provider_setting: string;
  groq: { has_key: boolean; key_hint: string; model: string; label: string };
  gemini: { has_key: boolean; key_hint: string; model: string; label: string };
  temperature: number;
  concurrency: number;
};
export type Doc = { name: string; text: string };
export type AppSummary = { id: string; label: number; name: string; loan_amount: number; credit_score: number; purpose: string };
export type DatasetInfo = {
  name: string; title: string; synthetic: boolean; source: string; description: string;
  dev: { n: number; defaults: number }; test: { n: number; defaults: number };
};
export type RunSummary = {
  id: string; created: number; system: string; label: string; status: string; goal: string;
  application_id?: string | null; ground_truth?: number | null; correct?: boolean | null;
  decision?: { recommendation: string; predicted_default: boolean } | null;
  metrics?: Record<string, number> | null; provider: string; model: string; simulated: boolean; error?: string | null;
};
export type AgentSpec = { id: string; role: string; task: string; prompt?: string; tools: string[]; depends_on: string[] };
export type Spec = { goal: string; agents: AgentSpec[] };

export const api = {
  health: () => req<ProviderInfo & { status: string }>("/api/health"),
  settings: () => req<Settings>("/api/settings"),
  saveSettings: (b: Record<string, unknown>) => req<Settings>("/api/settings", { method: "PUT", body: JSON.stringify(b) }),
  models: (provider: string) => req<{ models: string[] }>("/api/llm/models?provider=" + provider),
  testLlm: () => req<any>("/api/llm/test", { method: "POST" }),
  catalogue: () => req<any>("/api/catalogue"),
  datasets: () => req<DatasetInfo[]>("/api/datasets"),
  applications: (ds: string, split: string) => req<AppSummary[]>(`/api/datasets/${ds}/applications?split=${split}`),
  application: (ds: string, id: string) => req<any>(`/api/datasets/${ds}/applications/${id}`),
  importHomeCredit: (b: unknown) => req<any>("/api/datasets/import-homecredit", post(b)),
  preview: (b: unknown) => req<any>("/api/orchestrator/preview", post(b)),
  createRun: (b: unknown) => req<{ id: string }>("/api/runs", post(b)),
  runs: () => req<RunSummary[]>("/api/runs?limit=100"),
  run: (id: string) => req<any>("/api/runs/" + id),
  overview: () => req<any>("/api/overview"),
  createEval: (b: unknown) => req<{ id: string }>("/api/evaluations", post(b)),
  evals: () => req<any[]>("/api/evaluations"),
  evaluation: (id: string) => req<any>("/api/evaluations/" + id),
};
