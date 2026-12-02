"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Download, FlaskConical, Info, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Button, Card, CardHeader, Empty, ErrorNote, Field, PageHeader, ProgressBar, Select, Spinner, Td, Th, Toggle, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, num, pct, secs, SYSTEM_COLOR, usd } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const ORDER = ["agentforge", "hand_built", "single_llm", "agentforge_unconstrained"];

function AccuracyBars({ systems }: { systems: Record<string, any> }) {
  return (
    <div className="space-y-5">
      {ORDER.filter((k) => systems[k]).map((k) => {
        const s = systems[k];
        const [lo, hi] = s.accuracy_ci;
        return (
          <div key={k}>
            <div className="mb-1.5 flex items-baseline justify-between text-[13.5px]">
              <span className="text-ink">{s.label}</span>
              <span className="text-muted"><span className="text-[17px] text-ink">{pct(s.accuracy, 1)}</span> <span className="text-[12px]">95% CI {pct(lo)}–{pct(hi)}</span></span>
            </div>
            <div className="relative h-3 rounded-full bg-brand-50">
              <div className="h-full rounded-full" style={{ width: `${s.accuracy * 100}%`, background: SYSTEM_COLOR[k] }} />
              <div className="absolute top-1/2 h-[2px] -translate-y-1/2 bg-ink/45" style={{ left: `${lo * 100}%`, width: `${(hi - lo) * 100}%` }} />
              <div className="absolute top-1/2 h-3 w-px -translate-y-1/2 bg-ink/45" style={{ left: `${lo * 100}%` }} />
              <div className="absolute top-1/2 h-3 w-px -translate-y-1/2 bg-ink/45" style={{ left: `${hi * 100}%` }} />
              <div className="absolute -top-1 h-5 w-px border-l border-dashed border-ink/25" style={{ left: "50%" }} />
            </div>
          </div>
        );
      })}
      <p className="text-[12px] text-muted">Dashed line marks 50%, the chance level on a class-balanced test set. Whiskers are Wilson 95% intervals. Failed runs count as wrong.</p>
    </div>
  );
}

function Comparison({ systems }: { systems: Record<string, any> }) {
  const keys = ORDER.filter((k) => systems[k]);
  const rows: [string, (s: any) => string, string?][] = [
    ["Accuracy", (s) => pct(s.accuracy, 1), "Agreement with the dataset label"],
    ["Balanced accuracy", (s) => pct(s.balanced_accuracy, 1), "Average of recall on defaulters and repayers"],
    ["Recall on defaulters", (s) => pct(s.recall_default, 1)],
    ["Specificity (repayers)", (s) => pct(s.specificity, 1)],
    ["Explainability", (s) => pct(s.explainability, 1), "Claims linked to evidence that exists"],
    ["Hallucinated numbers", (s) => pct(s.hallucination_rate, 1), "Numbers not derivable from reference evidence"],
    ["Time per application", (s) => secs(s.seconds_mean)],
    ["Tokens per application", (s) => num(s.tokens_mean)],
    ["Notional cost per application", (s) => usd(s.cost_usd_mean), "List price. Free tier costs $0"],
    ["Agents per run", (s) => num(s.agents_mean, 1)],
    ["Flagged for human review", (s) => pct(s.human_review_rate)],
    ["Failed runs", (s) => `${s.failed} of ${s.n}`],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead><tr className="border-b border-line bg-brand-50/50"><Th>Metric</Th>{keys.map((k) => <Th key={k}><span className="inline-flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-full" style={{ background: SYSTEM_COLOR[k] }} />{systems[k].label}</span></Th>)}</tr></thead>
        <tbody>
          {rows.map(([label, f, hint]) => (
            <tr key={label} className="border-b border-line last:border-0">
              <Td><div>{label}</div>{hint && <div className="text-[11.5px] text-muted">{hint}</div>}</Td>
              {keys.map((k) => <Td key={k}>{f(systems[k])}</Td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Paired({ data }: { data: Record<string, any> }) {
  const names: Record<string, string> = { single_llm: "a single LLM", hand_built: "the hand-built team", agentforge_unconstrained: "unconstrained generation" };
  return (
    <div className="space-y-3">
      {Object.entries(data).map(([k, v]: any) => {
        const other = k.replace("agentforge_vs_", "");
        const sig = v.ci && (v.ci[0] > 0 || v.ci[1] < 0);
        return (
          <div key={k} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line px-4 py-3">
            <div className="text-[13.5px]">AgentForge minus {names[other] ?? other}</div>
            {v.diff == null ? <span className="text-muted">too few applications</span> : (
              <div className="flex items-center gap-3 text-[13.5px]">
                <span className="text-[17px]">{v.diff > 0 ? "+" : ""}{(v.diff * 100).toFixed(1)} pts</span>
                <span className="text-muted">95% CI {(v.ci[0] * 100).toFixed(1)} to {(v.ci[1] * 100).toFixed(1)}</span>
                <Badge tone={sig ? (v.diff > 0 ? "green" : "red") : "gray"}>{sig ? (v.diff > 0 ? "clear gain" : "clear loss") : "no clear difference"}</Badge>
              </div>
            )}
          </div>
        );
      })}
      <p className="text-[12px] text-muted">Paired bootstrap over applications (2,000 resamples). If the interval includes 0, the data cannot separate the two systems.</p>
    </div>
  );
}

function Orchestrator({ o }: { o: any }) {
  const c = o.constrained, u = o.unconstrained;
  const target = c.goals_correct >= 8;
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Card className="!p-5"><div className="text-[13px] text-muted">Goals with correct roles</div><div className="mt-2 text-[28px] font-light">{c.goals_correct}<span className="text-[16px] text-muted"> / {c.goals_total}</span></div><div className="mt-2"><Badge tone={target ? "green" : "amber"}>{target ? "meets ≥ 80% target" : "below 80% target"}</Badge></div></Card>
        <Card className="!p-5"><div className="text-[13px] text-muted">Valid specifications</div><div className="mt-2 text-[28px] font-light">{pct(c.valid_rate)}</div><div className="mt-2 text-[12.5px] text-muted">{num(c.attempts_mean, 2)} drafts on average</div></Card>
        <Card className="!p-5"><div className="text-[13px] text-muted">Role coverage / precision</div><div className="mt-2 text-[28px] font-light">{pct(c.coverage_mean)} <span className="text-[16px] text-muted">/ {pct(c.precision_mean)}</span></div><div className="mt-2 text-[12.5px] text-muted">Required roles found / generated roles needed</div></Card>
      </div>
      {u && (
        <div>
          <h3 className="mb-2 text-[13px] text-muted">Ablation: constrained vs unconstrained generation</h3>
          <table className="w-full rounded-xl border border-line">
            <thead><tr className="border-b border-line bg-brand-50/50"><Th>Arm</Th><Th>Passes validator</Th><Th>Correct role set</Th><Th>Role coverage</Th></tr></thead>
            <tbody>
              <tr className="border-b border-line"><Td>Constrained (catalogue + validator)</Td><Td>{pct(c.valid_rate)}</Td><Td>{pct(c.correct_rate)}</Td><Td>{pct(c.coverage_mean)}</Td></tr>
              <tr><Td>Unconstrained (free-form)</Td><Td>{pct(u.valid_rate)}</Td><Td>{pct(u.correct_rate)}</Td><Td>{pct(u.coverage_mean)}</Td></tr>
            </tbody>
          </table>
          <p className="mt-2 text-[12px] text-muted">Free-form role names are mapped to catalogue roles with a fixed keyword table before scoring, which favours the unconstrained arm if anything.</p>
        </div>
      )}
      <details className="rounded-xl border border-line">
        <summary className="cursor-pointer px-4 py-3 text-[13.5px]">Per-goal results</summary>
        <div className="overflow-x-auto border-t border-line">
          <table className="w-full">
            <thead><tr className="bg-brand-50/50"><Th>Goal</Th><Th>Required roles</Th><Th>Generated (last run)</Th><Th>Correct</Th></tr></thead>
            <tbody>
              {Array.from(new Set(c.rows.map((r: any) => r.goal))).map((g: any) => {
                const rs = c.rows.filter((r: any) => r.goal === g);
                const last = rs[rs.length - 1];
                const ok = rs.filter((r: any) => r.correct).length;
                return (
                  <tr key={g} className="border-t border-line align-top">
                    <Td className="max-w-[260px]">{g}</Td>
                    <Td className="text-[12px] text-muted">{last.required.map((x: string) => x.replace(/_/g, " ")).join(", ")}</Td>
                    <Td className="text-[12px] text-muted">{last.roles.map((x: string) => x.replace(/_/g, " ")).join(", ")}</Td>
                    <Td><Badge tone={ok === rs.length ? "green" : ok ? "amber" : "red"}>{ok}/{rs.length}</Badge></Td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

export default function Evaluation() {
  const ds = useApi(() => api.datasets(), []);
  const list = useApi(() => api.evals(), [], 5000);
  const [selected, setSelected] = useState<string | null>(null);
  const [dataset, setDataset] = useState("synthetic");
  const [split, setSplit] = useState("test");
  const [repeats, setRepeats] = useState(1);
  const [nApps, setNApps] = useState(10);
  const [sys, setSys] = useState({ agentforge: true, hand_built: true, single_llm: true });
  const [ablation, setAblation] = useState(true);
  const [orch, setOrch] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { if (!selected && list.data?.length) setSelected(list.data[0].id); }, [list.data, selected]);
  const ev = useApi(() => (selected ? api.evaluation(selected) : Promise.resolve(null)), [selected], (d: any) => (d && (d.status === "running" || d.status === "queued") ? 1500 : null));
  const e = ev.data;
  const info = ds.data?.find((d) => d.name === dataset);
  const total = (nApps || 0) * repeats * (Object.values(sys).filter(Boolean).length + (ablation ? 1 : 0));

  async function start() {
    setBusy(true); setError(null);
    try {
      const { id } = await api.createEval({ dataset, split, repeats, n_apps: nApps || null, ablation, orchestrator_eval: orch, systems: Object.entries(sys).filter(([, v]) => v).map(([k]) => k) });
      setSelected(id); list.reload();
    } catch (x) { setError((x as Error).message); }
    setBusy(false);
  }
  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(e, null, 2)], { type: "application/json" }));
    const a = document.createElement("a"); a.href = url; a.download = `${e.id}.json`; a.click(); URL.revokeObjectURL(url);
  };

  return (
    <>
      <PageHeader title="Evaluation" subtitle="Compare AgentForge, a hand-built team and a single LLM on the same held-out applications, with an ablation of constrained versus unconstrained generation." />
      {error && <div className="mb-5"><ErrorNote message={error} /></div>}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader title="Run a comparison" />
          <div className="space-y-4">
            <Field label="Dataset"><Select value={dataset} onChange={(x) => setDataset(x.target.value)}>{(ds.data ?? []).map((d) => <option key={d.name} value={d.name}>{d.title}</option>)}</Select></Field>
            {info && <p className="text-[12.5px] leading-relaxed text-muted">{info.synthetic ? "Synthetic labels come from a hidden noisy process. Use Home Credit for the real-data benchmark." : "Real default outcomes."}</p>}
            <div className="grid grid-cols-2 gap-3">
              <Field label="Split"><Select value={split} onChange={(x) => setSplit(x.target.value)}><option value="test">Test</option><option value="dev">Dev</option></Select></Field>
              <Field label="Repeats"><Select value={repeats} onChange={(x) => setRepeats(Number(x.target.value))}>{[1, 2, 3, 5].map((n) => <option key={n} value={n}>{n}×</option>)}</Select></Field>
            </div>
            <Field label="Applications" hint={`Up to ${info?.[split as "dev" | "test"]?.n ?? 24}, class-balanced.`}>
              <Select value={nApps} onChange={(x) => setNApps(Number(x.target.value))}>{[6, 10, 16, 24].map((n) => <option key={n} value={n}>{n}</option>)}</Select>
            </Field>
            <div className="space-y-3 border-t border-line pt-4">
              <Toggle checked={sys.agentforge} onChange={(v) => setSys({ ...sys, agentforge: v })} label="AgentForge (constrained)" />
              <Toggle checked={sys.hand_built} onChange={(v) => setSys({ ...sys, hand_built: v })} label="Hand-built team" />
              <Toggle checked={sys.single_llm} onChange={(v) => setSys({ ...sys, single_llm: v })} label="Single LLM" />
              <Toggle checked={ablation} onChange={setAblation} label="Ablation arm" hint="AgentForge without catalogue and validator" />
              <Toggle checked={orch} onChange={setOrch} label="Orchestrator test" hint="10 finance goals vs reference role sets" />
            </div>
            <div className="rounded-xl bg-brand-50 p-3 text-[12.5px] leading-relaxed text-muted">
              About <span className="text-ink">{num(total)}</span> assessments, each with several LLM calls. Free tiers are rate limited, so start small.
            </div>
            <Button className="w-full" busy={busy} onClick={start} disabled={!Object.values(sys).some(Boolean)} icon={<Play className="h-4 w-4" />}>Start evaluation</Button>
          </div>
          {list.data && list.data.length > 0 && (
            <div className="mt-6 border-t border-line pt-4">
              <div className="mb-2 text-[13px] text-muted">History</div>
              <div className="space-y-1.5">
                {list.data.slice(0, 6).map((x: any) => (
                  <button key={x.id} onClick={() => setSelected(x.id)} className={cx("flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13px] transition", selected === x.id ? "bg-brand-50" : "hover:bg-brand-50/60")}>
                    <span>{ago(x.created)} <span className="text-muted">· {x.config?.n_apps ?? "all"} apps × {x.config?.repeats}</span></span>
                    <Badge tone={x.status === "completed" ? "green" : x.status === "failed" ? "red" : "amber"}>{x.status}</Badge>
                  </button>
                ))}
              </div>
            </div>
          )}
        </Card>

        <div className="space-y-6 lg:col-span-2">
          {!e ? (
            ev.loading && selected ? <Spinner label="Loading" /> : <Empty title="No evaluation selected" hint="Run a comparison to see accuracy, cost, explainability and the ablation here." />
          ) : (
            <>
              <Card>
                <div className="flex flex-wrap items-center gap-2.5">
                  <Badge tone={e.status === "completed" ? "green" : e.status === "failed" ? "red" : "amber"}>{e.status}</Badge>
                  {e.simulated && <Badge tone="amber">offline simulation · not evidence</Badge>}
                  <Badge tone="outline">{e.simulated ? "no model" : e.model}</Badge>
                  <Badge tone="outline">{e.config.dataset} · {e.config.split}</Badge>
                  <Badge tone="outline">{e.config.repeats}× repeats</Badge>
                  {e.dataset_info && <Badge tone="outline">{e.dataset_info.n_apps} apps · {e.dataset_info.defaults} defaulters</Badge>}
                  {e.status === "completed" && <Button variant="ghost" size="sm" className="ml-auto" onClick={download} icon={<Download className="h-4 w-4" />}>JSON</Button>}
                </div>
                {(e.status === "running" || e.status === "queued") && (
                  <div className="mt-4"><ProgressBar value={e.progress.total ? e.progress.done / e.progress.total : 0} /><div className="mt-2 text-[12.5px] text-muted">{e.progress.done} of {e.progress.total} runs finished</div></div>
                )}
                {e.error && <div className="mt-4"><ErrorNote message={e.error} /></div>}
              </Card>

              {e.results && (
                <>
                  <Card><CardHeader title="Accuracy" hint="Decision agreement with the dataset label on the held-out split." /><AccuracyBars systems={e.results.systems} /></Card>
                  <Card pad={false}><div className="px-6 pt-6"><CardHeader title="Full comparison" /></div><Comparison systems={e.results.systems} /></Card>
                  {Object.keys(e.results.paired_accuracy_difference ?? {}).length > 0 && <Card><CardHeader title="Is the difference real?" hint="Paired comparison on the same applications." /><Paired data={e.results.paired_accuracy_difference} /></Card>}
                </>
              )}
              {e.orchestrator && <Card><CardHeader title="Meta-orchestrator quality" hint="Does the generated team contain every role the goal requires, and does it pass validation?" /><Orchestrator o={e.orchestrator} /></Card>}
              {e.failures?.length > 0 && (
                <Card><CardHeader title="Failed runs" hint="Counted as wrong answers above." />
                  <ul className="space-y-1.5 text-[12.5px] text-muted">{e.failures.slice(0, 6).map((f: any, i: number) => <li key={i}><span className="text-ink">{f.system}</span> · {f.app_id}: {f.error}</li>)}</ul>
                </Card>
              )}
            </>
          )}

          <Card>
            <CardHeader title="How the comparison stays fair" right={<Info className="h-4 w-4 text-brand-500" />} />
            <ul className="space-y-2 text-[13.5px] leading-relaxed text-muted">
              {[
                "Every system uses the same model, temperature, tools, decision policy and report schema.",
                "Splits are class-balanced. The hand-built team is tuned on the dev split only; results here use the held-out test split.",
                "Task order is shuffled with a fixed seed so no system always runs first.",
                "A failed run counts as a wrong answer, so crashing cannot raise a score.",
                "Orchestration calls count toward AgentForge time, tokens and cost.",
                "Numbers in every report are audited against the same system-independent reference evidence.",
                "No protected attributes (gender, religion, caste, race, marital status) exist in the documents, and the compliance tool checks for them.",
                "Intervals are reported, not just averages. A small test set means wide intervals; say so in the paper.",
              ].map((t) => <li key={t} className="flex gap-2.5"><FlaskConical className="mt-1 h-3.5 w-3.5 shrink-0 text-brand-500" />{t}</li>)}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
