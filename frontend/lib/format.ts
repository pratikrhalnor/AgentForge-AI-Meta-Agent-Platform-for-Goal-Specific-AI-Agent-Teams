export const pct = (v: number | null | undefined, d = 0) => (v == null ? "–" : (v * 100).toFixed(d) + "%");
export const num = (v: number | null | undefined, d = 0) => (v == null ? "–" : v.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
export const money = (v: number | null | undefined) => (v == null ? "–" : "$" + v.toLocaleString("en-US", { maximumFractionDigits: 0 }));
export const usd = (v: number | null | undefined) => (v == null ? "–" : v < 0.01 ? "$" + v.toFixed(5) : "$" + v.toFixed(3));
export const secs = (v: number | null | undefined) => (v == null ? "–" : v < 60 ? v.toFixed(1) + "s" : Math.floor(v / 60) + "m " + Math.round(v % 60) + "s");
export const ago = (ts: number) => {
  const d = Date.now() / 1000 - ts;
  if (d < 60) return "just now";
  if (d < 3600) return Math.floor(d / 60) + " min ago";
  if (d < 86400) return Math.floor(d / 3600) + " h ago";
  return new Date(ts * 1000).toLocaleDateString();
};
export const human = (s: string) => s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
export const SYSTEM_COLOR: Record<string, string> = {
  agentforge: "#2b8a5a",
  hand_built: "#76bc94",
  single_llm: "#b9cbbf",
  agentforge_unconstrained: "#dcc88f",
};
