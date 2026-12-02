"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import AgentGraph, { type NodeStatus } from "@/components/AgentGraph";
import ReportView from "@/components/ReportView";
import { Badge, Card, CardHeader, ErrorNote, PageHeader, Spinner, statusTone, cx } from "@/components/ui";
import { api, type AgentSpec } from "@/lib/api";
import { num, secs, usd } from "@/lib/format";
import { useApi } from "@/lib/hooks";

function describe(e: any): { text: string; tone: "info" | "ok" | "warn" | "err" } {
  const d = e.data ?? {};
  switch (e.type) {
    case "run_started": return { text: "Run started", tone: "info" };
    case "orchestrator_started": return { text: d.constrained ? "Orchestrator is designing the team from the finance catalogue" : "Orchestrator is designing a team with no constraints", tone: "info" };
    case "spec_attempt": return { text: d.errors?.length ? `Draft ${d.attempt} rejected: ${d.errors.length} validator error${d.errors.length > 1 ? "s" : ""}` : `Draft ${d.attempt} generated`, tone: d.errors?.length ? "warn" : "ok" };
    case "spec_validated": return { text: `Team validated: ${d.agents} agents`, tone: "ok" };
    case "spec_ready": return { text: d.valid ? "Workflow graph built" : "Team could not be run", tone: d.valid ? "ok" : "err" };
    case "agent_started": return { text: `${String(d.agent).replace(/_/g, " ")} started`, tone: "info" };
    case "tool_called": return { text: `${String(d.agent).replace(/_/g, " ")} ran ${String(d.tool).replace(/_/g, " ")}`, tone: "info" };
    case "agent_finished": return { text: `${String(d.agent_id ?? d.agent).replace(/_/g, " ")} ${d.status === "ok" ? "finished" : "failed"}${d.verdict ? ` · ${d.verdict}` : ""}`, tone: d.status === "ok" ? "ok" : "err" };
    case "run_finished": return { text: d.status === "completed" ? "Run completed" : `Run failed${d.error ? ": " + d.error : ""}`, tone: d.status === "completed" ? "ok" : "err" };
    default: return { text: e.type, tone: "info" };
  }
}

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const cat = useApi(() => api.catalogue(), []);
  const { data: rec, error } = useApi(() => api.run(id), [id], (d: any) => (!d || d.status === "running" ? 800 : null));
  const [openSpec, setOpenSpec] = useState(false);
  const titles = useMemo(() => Object.fromEntries((cat.data?.roles ?? []).map((r: any) => [r.name, r.title])), [cat.data]);

  const events: any[] = rec?.events ?? [];
  const specEv = [...events].reverse().find((e) => e.type === "spec_ready");
  let agents: AgentSpec[] = specEv?.data?.spec?.agents ?? rec?.result?.spec?.agents ?? [];
  if (rec?.system === "single_llm") agents = [{ id: "single_llm", role: "single_prompt", task: "", tools: [], depends_on: [] }];

  const status: Record<string, NodeStatus> = {};
  const verdicts: Record<string, string> = {};
  agents.forEach((a) => (status[a.id] = "pending"));
  events.forEach((e) => {
    if (e.type === "agent_started" && status[e.data.agent] !== undefined) status[e.data.agent] = "running";
    if (e.type === "agent_finished") {
      const k = e.data.agent_id ?? e.data.agent;
      status[k] = e.data.status === "ok" ? "done" : "failed";
      if (e.data.verdict) verdicts[k] = e.data.verdict;
    }
  });

  if (error && !rec) return <ErrorNote message={error} />;
  if (!rec) return <Spinner label="Loading run" />;
  const res = rec.result;
  const running = rec.status === "running";
  const phase = events.some((e) => e.type === "run_finished") ? 4 : events.some((e) => e.type === "agent_started") ? 3 : events.some((e) => e.type === "spec_validated") ? 2 : events.some((e) => e.type === "orchestrator_started") ? 1 : 0;
  const stages = rec.system === "single_llm" ? ["Prompt", "Answer", "Audit"] : rec.system === "hand_built" ? ["Fixed team", "Agents", "Report"] : ["Orchestrate", "Validate", "Agents", "Report"];
  const m = rec.metrics ?? res?.metrics;

  return (
    <>
      <PageHeader
        title={rec.label}
        subtitle={rec.goal}
        actions={<><Badge tone={statusTone(rec.status)}>{running && <span className="relative h-1.5 w-1.5 rounded-full bg-amber-ink" />}{rec.status}</Badge><Badge tone="outline">{rec.simulated ? "offline simulation" : rec.model}</Badge></>}
      />
      {rec.error && <div className="mb-5"><ErrorNote message={rec.error} /></div>}

      <Card className="mb-6">
        <CardHeader title="Agent team" hint={rec.system === "single_llm" ? "One prompt over the raw documents. No tools." : "Nodes light up as LangGraph executes each agent."}
          right={<div className="hidden items-center gap-2 text-[12.5px] text-muted sm:flex">{stages.map((s, i) => <span key={s} className={cx("rounded-full px-2.5 py-1", i < (running ? Math.min(phase, stages.length) : stages.length) ? "bg-brand-100 text-brand-800" : "bg-[#eef2ef]")}>{s}</span>)}</div>} />
        {agents.length ? <AgentGraph agents={agents} status={status} verdicts={verdicts} titles={{ ...titles, single_prompt: "Single LLM" }} /> : <Spinner label="Orchestrator is designing the team…" />}
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {res?.report ? <ReportView report={res.report} audit={res.audit} /> : (
            <Card><div className="flex min-h-40 items-center justify-center">{running ? <Spinner label="Agents are working. The report appears when the last agent finishes." /> : <span className="text-[14px] text-muted">No report was produced.</span>}</div></Card>
          )}

          {res?.agent_outputs?.length > 1 && (
            <Card>
              <CardHeader title="Agent outputs" hint="What each agent concluded from its tool evidence." />
              <div className="space-y-2">
                {res.agent_outputs.filter((a: any) => !a.is_report).map((a: any) => (
                  <details key={a.agent_id} className="group rounded-xl border border-line">
                    <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3">
                      <span className="text-[14px] text-ink">{titles[a.role] ?? a.agent_id}</span>
                      {a.verdict && <Badge tone="green">{a.verdict}</Badge>}
                      <span className="ml-auto text-[12.5px] text-muted">{a.tools?.join(", ")}</span>
                      <ChevronDown className="h-4 w-4 text-muted transition group-open:rotate-180" />
                    </summary>
                    <div className="space-y-2 border-t border-line bg-brand-50/40 px-4 py-3 text-[13px]">
                      <p className="text-ink">{a.summary}</p>
                      {a.findings?.map((f: any, i: number) => (
                        <div key={i} className="flex items-start gap-2 text-muted"><span className={cx("mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full", f.severity === "risk" ? "bg-rose-ink" : f.severity === "warning" ? "bg-amber-ink" : "bg-brand-500")} />{f.statement}</div>
                      ))}
                      {a.error && <div className="text-rose-ink">{a.error}</div>}
                    </div>
                  </details>
                ))}
              </div>
            </Card>
          )}

          {res?.attempts?.length > 0 && (
            <Card>
              <CardHeader title="Orchestrator and validator" hint={`${res.attempts.length} draft${res.attempts.length > 1 ? "s" : ""}. Rejected drafts are sent back with the validator's errors, up to 2 times.`} />
              <div className="space-y-2">
                {res.attempts.map((a: any) => (
                  <div key={a.attempt} className="rounded-xl border border-line p-3.5 text-[13px]">
                    <div className="mb-1 flex items-center gap-2"><span className="text-ink">Draft {a.attempt}</span>{a.errors?.length ? <Badge tone="red">rejected</Badge> : <Badge tone="green">valid</Badge>}</div>
                    {a.errors?.length ? <ul className="list-disc space-y-1 pl-4 text-rose-ink">{a.errors.map((e: string, i: number) => <li key={i}>{e}</li>)}</ul> : <span className="text-muted">Passed every rule: 3–7 agents, roles and tools in catalogue, acyclic, report agent last.</span>}
                    {a.would_fail_constrained_validation?.length > 0 && <div className="mt-2 text-muted">Would fail the constrained validator: {a.would_fail_constrained_validation.slice(0, 3).join("; ")}</div>}
                  </div>
                ))}
              </div>
              {res.spec && (
                <button onClick={() => setOpenSpec(!openSpec)} className="mt-3 text-[13px] text-brand-700">{openSpec ? "Hide" : "Show"} final JSON specification</button>
              )}
              {openSpec && <pre className="mt-2 max-h-80 overflow-auto rounded-xl bg-brand-50 p-4 font-mono text-[12px] leading-relaxed text-ink">{JSON.stringify(res.spec, null, 2)}</pre>}
            </Card>
          )}
        </div>

        <div className="space-y-6">
          {rec.status !== "running" && rec.ground_truth != null && res?.decision && (
            <Card>
              <CardHeader title="Outcome check" hint="Revealed after the run." />
              <div className="space-y-2 text-[13.5px]">
                <div className="flex justify-between"><span className="text-muted">Actual outcome</span><span>{rec.ground_truth === 1 ? "Defaulted" : "Repaid"}</span></div>
                <div className="flex justify-between"><span className="text-muted">System advised</span><span>{res.decision.recommendation}</span></div>
                <div className="flex justify-between"><span className="text-muted">Verdict</span><Badge tone={rec.correct ? "green" : "red"}>{rec.correct ? "correct" : "incorrect"}</Badge></div>
              </div>
            </Card>
          )}
          <Card>
            <CardHeader title="Cost and time" hint="Orchestration calls are included for AgentForge." />
            <dl className="space-y-2.5 text-[13.5px]">
              {[["Wall time", secs(m?.seconds)], ["LLM calls", num(m?.llm_calls)], ["Tokens in / out", `${num(m?.tokens_in)} / ${num(m?.tokens_out)}`], ["Notional cost", usd(m?.notional_cost_usd)], ["Agents run", num(m?.agents)], ["Retries", num(m?.retries)]].map(([k, v]) => (
                <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd>{v}</dd></div>
              ))}
            </dl>
            <p className="mt-3 text-[12px] leading-relaxed text-muted">Notional cost uses list prices. Free-tier keys cost $0.</p>
          </Card>
          <Card>
            <CardHeader title="Activity" />
            <ol className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
              {events.map((e) => {
                const d = describe(e);
                return (
                  <li key={e.seq} className="flex gap-2.5 text-[13px]">
                    <span className={cx("mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full", d.tone === "ok" ? "bg-brand-500" : d.tone === "warn" ? "bg-amber-ink" : d.tone === "err" ? "bg-rose-ink" : "bg-[#b9cbbf]")} />
                    <span className="text-ink">{d.text}</span>
                  </li>
                );
              })}
              {running && <li className="pl-4"><Spinner /></li>}
            </ol>
          </Card>
          <Link href="/assess" className="block text-center text-[13px] text-brand-700">Run another assessment</Link>
        </div>
      </div>
    </>
  );
}
