"use client";
import { ArrowRight, Boxes, Cpu, FlaskConical, History, ShieldCheck, Sparkles, Target } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { ago, pct, SYSTEM_COLOR } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { Badge, Button, Card, CardHeader, Empty, PageHeader, Spinner, Stat, statusTone, Td, Th } from "@/components/ui";

const STEPS = [
  { t: "Financial goal", d: "A plain-language goal such as “assess this loan application”.", i: Target },
  { t: "Constrained orchestrator", d: "An LLM picks roles only from the finance catalogue and tool registry.", i: Sparkles },
  { t: "Schema validator", d: "3–7 agents, acyclic graph, mandatory report agent. Up to 2 revisions.", i: ShieldCheck },
  { t: "Agent factory + LangGraph", d: "Agents are built from the spec and run by dependency.", i: Boxes },
  { t: "Traceable report", d: "Every claim links to the agent and tool that produced it.", i: Cpu },
];

export default function Overview() {
  const { data, error, loading } = useApi(() => api.overview(), [], 8000);
  const ev = data?.latest_evaluation;
  const sys = ev?.results?.systems as Record<string, { label: string; accuracy: number; balanced_accuracy: number }> | undefined;

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="AgentForge generates a team of AI agents for a financial goal, validates it against a finance role catalogue, runs it as a LangGraph workflow, and compares it with a single LLM and a hand-built team."
        actions={<Link href="/assess"><Button icon={<Sparkles className="h-4 w-4" />}>New assessment</Button></Link>}
      />
      {error && <div className="mb-6 rounded-xl bg-rose-soft px-4 py-3 text-[13.5px] text-rose-ink">{error}</div>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 fade-up">
        <Stat label="Assessments run" value={data?.runs ?? "–"} icon={<History className="h-4 w-4" />} hint="Stored in local SQLite" />
        <Stat label="Evaluations" value={data?.evaluations ?? "–"} icon={<FlaskConical className="h-4 w-4" />} hint="Three systems plus ablation" />
        <Stat label="Language model" value={<span className="text-[20px]">{data ? (data.simulated ? "Offline" : data.provider) : "–"}</span>} icon={<Cpu className="h-4 w-4" />} hint={data?.model} />
        <Stat label="Finance roles" value="7" icon={<Boxes className="h-4 w-4" />} hint="7 registered tools" />
      </div>

      <Card className="mt-6">
        <CardHeader title="How a run works" hint="The constraint is the contribution: the LLM chooses, the catalogue and validator decide what is allowed." />
        <ol className="grid gap-3 md:grid-cols-5">
          {STEPS.map((s, i) => (
            <li key={s.t} className="relative rounded-xl border border-line bg-brand-50/40 p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-brand-600 ring-1 ring-brand-200"><s.i className="h-4 w-4" /></span>
                <span className="text-[12px] text-muted">0{i + 1}</span>
              </div>
              <div className="text-[13.5px] text-ink font-normal">{s.t}</div>
              <p className="mt-1 text-[12.5px] leading-relaxed text-muted">{s.d}</p>
            </li>
          ))}
        </ol>
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3" pad={false}>
          <div className="px-6 pt-6"><CardHeader title="Recent assessments" right={<Link href="/runs" className="flex items-center gap-1 text-[13px] text-brand-700">All runs <ArrowRight className="h-3.5 w-3.5" /></Link>} /></div>
          {loading ? <div className="p-6"><Spinner label="Loading" /></div> : !data?.recent_runs?.length ? (
            <div className="p-6 pt-0"><Empty title="No assessments yet" hint="Run your first loan assessment to see the generated team, the live workflow and the traceable report." action={<Link href="/assess"><Button>Start an assessment</Button></Link>} /></div>
          ) : (
            <table className="w-full">
              <thead><tr className="border-y border-line bg-brand-50/50"><Th>System</Th><Th>Application</Th><Th>Decision</Th><Th>When</Th></tr></thead>
              <tbody>
                {data.recent_runs.map((r: any) => (
                  <tr key={r.id} className="border-b border-line last:border-0 hover:bg-brand-50/40">
                    <Td><Link href={`/runs/${r.id}`} className="text-brand-700">{r.label}</Link></Td>
                    <Td className="font-mono text-[12.5px] text-muted">{r.application_id ?? "custom"}</Td>
                    <Td>{r.decision ? <Badge tone={r.decision.recommendation === "DECLINE" ? "red" : "green"}>{r.decision.recommendation}</Badge> : <Badge tone={statusTone(r.status)}>{r.status}</Badge>}</Td>
                    <Td className="text-muted">{ago(r.created)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Latest evaluation" right={<Link href="/evaluation" className="flex items-center gap-1 text-[13px] text-brand-700">Open <ArrowRight className="h-3.5 w-3.5" /></Link>} />
          {!sys ? (
            <Empty title="No evaluation yet" hint="Run the three-system comparison on the held-out test split." action={<Link href="/evaluation"><Button variant="soft">Run evaluation</Button></Link>} />
          ) : (
            <div className="space-y-4">
              {ev.simulated && <Badge tone="amber">Offline simulation, not evidence</Badge>}
              {Object.entries(sys).map(([k, v]) => (
                <div key={k}>
                  <div className="mb-1.5 flex justify-between text-[13px]"><span>{v.label}</span><span className="text-muted">{pct(v.accuracy)}</span></div>
                  <div className="h-2.5 rounded-full bg-brand-50"><div className="h-full rounded-full" style={{ width: `${v.accuracy * 100}%`, background: SYSTEM_COLOR[k] }} /></div>
                </div>
              ))}
              <p className="text-[12.5px] text-muted">Accuracy on {ev.dataset_info?.n_apps} held-out applications. Open Evaluation for confidence intervals and cost.</p>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
