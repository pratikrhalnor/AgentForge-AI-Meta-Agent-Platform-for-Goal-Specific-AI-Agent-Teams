"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Check, Wrench } from "lucide-react";
import { Badge, Card, CardHeader, ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";

export default function Catalogue() {
  const { data, error, loading } = useApi(() => api.catalogue(), []);
  if (error) return <ErrorNote message={error} />;
  if (loading || !data) return <Spinner label="Loading" />;
  const c = data.constraints;
  return (
    <>
      <PageHeader title="Catalogue and constraints" subtitle="The orchestrator can only choose roles from this catalogue, and each role can only use the tools registered for it. The validator rejects anything else." />
      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {data.roles.map((r: any) => (
          <Card key={r.name} className="fade-up">
            <div className="mb-2 flex items-start justify-between gap-2">
              <h3 className="text-[15px] text-ink">{r.title}</h3>
              {r.mandatory && <Badge tone="green">mandatory</Badge>}
            </div>
            <p className="min-h-[60px] text-[13.5px] leading-relaxed text-muted">{r.description}</p>
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3.5">
              <Wrench className="h-3.5 w-3.5 text-brand-500" />
              {r.allowed_tools.map((t: string) => <Badge key={t} tone="outline"><span className="font-mono text-[11.5px]">{t}</span></Badge>)}
            </div>
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Validation rules" hint="Failing any rule sends the specification back to the orchestrator, up to twice." />
          <ul className="space-y-2.5 text-[13.5px]">
            {[
              `${c.min_agents} to ${c.max_agents} agents per team`,
              "Every role comes from the finance catalogue; one agent per role",
              "Every tool is in the registry and allowed for that role",
              "Dependencies reference real agents and form no cycle",
              "Exactly one report agent, which consumes every other agent and is last",
            ].map((t) => <li key={t} className="flex gap-2.5"><Check className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />{t}</li>)}
          </ul>
        </Card>
        <Card>
          <CardHeader title="Tool registry" hint="Plain deterministic Python, so every number is reproducible." />
          <ul className="space-y-3">
            {data.tools.map((t: any) => (
              <li key={t.name} className="text-[13.5px]"><span className="font-mono text-[12.5px] text-brand-800">{t.name}</span><div className="text-muted">{t.description}</div></li>
            ))}
          </ul>
        </Card>
      </div>
      <Card className="mt-6">
        <CardHeader title="Shared decision policy" hint="Given identically to AgentForge, the hand-built team and the single LLM, so no system gets an easier rubric." />
        <pre className="whitespace-pre-wrap rounded-xl bg-brand-50 p-4 font-mono text-[12.5px] leading-relaxed text-ink">{data.decision_policy}</pre>
      </Card>
    </>
  );
}
