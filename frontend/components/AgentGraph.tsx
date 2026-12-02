"use client";
import type { AgentSpec } from "@/lib/api";
import { human } from "@/lib/format";

export type NodeStatus = "pending" | "running" | "done" | "failed";
const W = 204, H = 62, GX = 64, GY = 22;

function layout(agents: AgentSpec[]) {
  const byId = new Map(agents.map((a) => [a.id, a]));
  const depth = new Map<string, number>();
  const d = (id: string, seen: string[] = []): number => {
    if (depth.has(id)) return depth.get(id)!;
    if (seen.includes(id)) return 0;
    const deps = (byId.get(id)?.depends_on ?? []).filter((x) => byId.has(x));
    const v = deps.length ? 1 + Math.max(...deps.map((x) => d(x, [...seen, id]))) : 0;
    depth.set(id, v);
    return v;
  };
  agents.forEach((a) => d(a.id));
  const cols: string[][] = [];
  agents.forEach((a) => {
    const k = depth.get(a.id) ?? 0;
    (cols[k] ??= []).push(a.id);
  });
  const maxRows = Math.max(...cols.map((c) => c?.length ?? 0), 1);
  const height = maxRows * H + (maxRows - 1) * GY;
  const pos = new Map<string, { x: number; y: number }>();
  cols.forEach((c, i) => {
    const colH = c.length * H + (c.length - 1) * GY;
    c.forEach((id, j) => pos.set(id, { x: i * (W + GX), y: (height - colH) / 2 + j * (H + GY) }));
  });
  return { pos, width: cols.length * W + (cols.length - 1) * GX, height };
}

const STYLE: Record<NodeStatus, { fill: string; stroke: string; dot: string; text: string }> = {
  pending: { fill: "#fbfdfb", stroke: "#dbe7de", dot: "#c3d3c8", text: "#7a8d81" },
  running: { fill: "#f0f8f3", stroke: "#4aa575", dot: "#2b8a5a", text: "#1b583a" },
  done: { fill: "#e8f5ed", stroke: "#a1d3b4", dot: "#2b8a5a", text: "#1b583a" },
  failed: { fill: "#fdf1ef", stroke: "#eab9b3", dot: "#c4574d", text: "#a8433b" },
};

export default function AgentGraph({
  agents, status, verdicts, titles,
}: {
  agents: AgentSpec[];
  status: Record<string, NodeStatus>;
  verdicts?: Record<string, string>;
  titles?: Record<string, string>;
}) {
  if (!agents.length) return null;
  const { pos, width, height } = layout(agents);
  const pad = 14;
  return (
    <div className="overflow-x-auto">
      <svg width={width + pad * 2} height={height + pad * 2} viewBox={`${-pad} ${-pad} ${width + pad * 2} ${height + pad * 2}`} className="mx-auto block">
        {agents.flatMap((a) =>
          (a.depends_on ?? []).map((dep) => {
            const s = pos.get(dep), t = pos.get(a.id);
            if (!s || !t) return null;
            const x1 = s.x + W, y1 = s.y + H / 2, x2 = t.x, y2 = t.y + H / 2;
            const live = status[dep] === "done" && status[a.id] !== "pending";
            return (
              <path
                key={`${dep}-${a.id}`}
                d={`M${x1} ${y1} C${x1 + GX / 2} ${y1}, ${x2 - GX / 2} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke={live ? "#76bc94" : "#d3e2d8"}
                strokeWidth={1.6}
              />
            );
          }),
        )}
        {agents.map((a) => {
          const p = pos.get(a.id)!;
          const st = status[a.id] ?? "pending";
          const c = STYLE[st];
          const title = titles?.[a.role] ?? human(a.role ?? a.id);
          const verdict = verdicts?.[a.id];
          return (
            <g key={a.id} transform={`translate(${p.x},${p.y})`}>
              <rect width={W} height={H} rx={14} fill={c.fill} stroke={c.stroke} strokeWidth={st === "running" ? 1.8 : 1.2} />
              <circle cx={20} cy={H / 2} r={5} fill={c.dot}>
                {st === "running" && <animate attributeName="opacity" values="1;0.35;1" dur="1.2s" repeatCount="indefinite" />}
              </circle>
              <text x={36} y={26} fontSize={13} fill={c.text} fontWeight={450}>{title.length > 23 ? title.slice(0, 22) + "…" : title}</text>
              <text x={36} y={44} fontSize={11.5} fill="#7a8d81">
                {verdict && st === "done" ? (verdict.length > 22 ? verdict.slice(0, 21) + "…" : verdict) : (a.tools?.[0] ?? a.id).replace(/_/g, " ")}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
