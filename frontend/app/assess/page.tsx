"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { CircleAlert, CircleCheck, Play, Wand2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import AgentGraph from "@/components/AgentGraph";
import { Badge, Button, Card, CardHeader, ErrorNote, Field, PageHeader, Segmented, Select, Spinner, Tabs, Textarea, cx } from "@/components/ui";
import { api, type Doc } from "@/lib/api";
import { money } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const SYSTEMS = [
  { value: "agentforge", label: "AgentForge", hint: "Generated team, validated" },
  { value: "hand_built", label: "Hand-built", hint: "Fixed expert team" },
  { value: "single_llm", label: "Single LLM", hint: "One prompt, no tools" },
  { value: "agentforge_unconstrained", label: "Unconstrained", hint: "Ablation: no catalogue" },
] as const;

export default function Assess() {
  const router = useRouter();
  const cat = useApi(() => api.catalogue(), []);
  const ds = useApi(() => api.datasets(), []);
  const [system, setSystem] = useState<string>("agentforge");
  const [goal, setGoal] = useState("Assess this loan application and recommend whether to approve or decline it.");
  const [dataset, setDataset] = useState("synthetic");
  const [split, setSplit] = useState("test");
  const apps = useApi(() => api.applications(dataset, split), [dataset, split]);
  const [appId, setAppId] = useState<string | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [original, setOriginal] = useState<Doc[]>([]);
  const [tab, setTab] = useState(0);
  const [preview, setPreview] = useState<any>(null);
  const [busy, setBusy] = useState<"" | "preview" | "run">("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { setAppId(null); setDocs([]); }, [dataset, split]);
  useEffect(() => {
    if (!appId) return;
    api.application(dataset, appId).then((a) => { setDocs(a.documents); setOriginal(a.documents); setTab(0); }).catch((e) => setError(e.message));
  }, [appId, dataset]);

  const titles = useMemo(() => Object.fromEntries((cat.data?.roles ?? []).map((r: any) => [r.name, r.title])), [cat.data]);
  const edited = docs.length > 0 && JSON.stringify(docs) !== JSON.stringify(original);
  const usesTeam = system === "agentforge" || system === "agentforge_unconstrained";

  async function doPreview() {
    setBusy("preview"); setError(null); setPreview(null);
    try { setPreview(await api.preview({ goal, constrained: system !== "agentforge_unconstrained" })); }
    catch (e) { setError((e as Error).message); }
    setBusy("");
  }
  async function doRun() {
    setBusy("run"); setError(null);
    try {
      const { id } = await api.createRun({ system, goal, documents: docs, application: appId ? { dataset, id: appId } : null });
      router.push(`/runs/${id}`);
    } catch (e) { setError((e as Error).message); setBusy(""); }
  }

  const last = preview?.attempts?.[preview.attempts.length - 1];
  const graphAgents = preview?.spec?.agents ?? [];

  return (
    <>
      <PageHeader title="New assessment" subtitle="Describe the goal, pick a system and an application. AgentForge designs the team, validates it, then runs it live." />
      {error && <div className="mb-5"><ErrorNote message={error} /></div>}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Card>
            <CardHeader title="1 · Goal and system" />
            <div className="space-y-5">
              <Field label="Financial goal" hint="The orchestrator reads this to decide which roles the team needs. Try a narrower goal such as a KYC check to see a smaller team.">
                <Textarea rows={2} value={goal} onChange={(e) => setGoal(e.target.value)} />
              </Field>
              <div className="flex flex-wrap gap-2">
                {(cat.data?.reference_goals ?? []).slice(0, 5).map((g: any) => (
                  <button key={g.goal} onClick={() => setGoal(g.goal)} className="rounded-full border border-line bg-white px-3 py-1 text-[12.5px] text-muted transition hover:border-brand-300 hover:text-ink">
                    {g.goal.length > 46 ? g.goal.slice(0, 45) + "…" : g.goal}
                  </button>
                ))}
              </div>
              <Field label="System">
                <Segmented value={system} onChange={setSystem} options={SYSTEMS.map((s) => ({ ...s }))} />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="2 · Application documents" hint="Choose a sample application. Documents are plain text and can be edited before the run." />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Dataset">
                <Select value={dataset} onChange={(e) => setDataset(e.target.value)}>
                  {(ds.data ?? []).map((d) => <option key={d.name} value={d.name}>{d.title}</option>)}
                </Select>
              </Field>
              <Field label="Split"><Select value={split} onChange={(e) => setSplit(e.target.value)}><option value="test">Test (held out)</option><option value="dev">Dev (for tuning)</option></Select></Field>
            </div>
            <div className="mt-4 max-h-64 overflow-y-auto rounded-xl border border-line">
              {apps.loading ? <div className="p-4"><Spinner label="Loading applications" /></div> : (apps.data ?? []).map((a) => (
                <button key={a.id} onClick={() => setAppId(a.id)} className={cx("flex w-full items-center justify-between gap-3 border-b border-line px-4 py-2.5 text-left last:border-0 transition", appId === a.id ? "bg-brand-50" : "hover:bg-brand-50/50")}>
                  <span><span className="block text-[13.5px] text-ink">{a.name}</span><span className="font-mono text-[12px] text-muted">{a.id}</span></span>
                  <span className="text-right text-[12.5px] text-muted">{money(a.loan_amount)}<br />{a.purpose}</span>
                </button>
              ))}
            </div>
            <p className="mt-2 text-[12.5px] text-muted">The true outcome is hidden until the run finishes, so it cannot influence your reading.</p>

            {docs.length > 0 && (
              <div className="mt-5">
                <div className="mb-3 flex items-center justify-between">
                  <Tabs value={String(tab)} onChange={(v) => setTab(Number(v))} tabs={docs.map((d, i) => ({ value: String(i), label: d.name.replace(/\.txt$/, "").replace(/_/g, " ") }))} />
                  {edited && <Button size="sm" variant="ghost" onClick={() => setDocs(original)}>Reset edits</Button>}
                </div>
                <Textarea rows={11} className="font-mono text-[12.5px]" value={docs[tab]?.text ?? ""} onChange={(e) => setDocs(docs.map((d, i) => (i === tab ? { ...d, text: e.target.value } : d)))} />
                {edited && <p className="mt-2 text-[12.5px] text-amber-ink">Edited documents run normally, but the result will not be scored against the dataset label.</p>}
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card className="lg:sticky lg:top-20">
            <CardHeader title="3 · Team" hint={usesTeam ? "Preview what the orchestrator would build for this goal." : system === "hand_built" ? "The hand-built team is fixed: 7 agents." : "A single prompt reads all documents. No team, no tools."} />
            {usesTeam && (
              <Button variant="soft" busy={busy === "preview"} onClick={doPreview} icon={<Wand2 className="h-4 w-4" />} className="w-full">Preview generated team</Button>
            )}
            {busy === "preview" && <div className="mt-4"><Spinner label="Orchestrator is designing the team…" /></div>}
            {preview && (
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  {last?.errors?.length === 0 || preview.valid
                    ? <Badge tone="green"><CircleCheck className="h-3.5 w-3.5" /> valid</Badge>
                    : <Badge tone="red"><CircleAlert className="h-3.5 w-3.5" /> rejected</Badge>}
                  <Badge tone="outline">{preview.attempts.length} draft{preview.attempts.length > 1 ? "s" : ""}</Badge>
                  <Badge tone="outline">{graphAgents.length} agents</Badge>
                </div>
                {graphAgents.length > 0 && <AgentGraph agents={graphAgents} titles={titles} status={Object.fromEntries(graphAgents.map((a: any) => [a.id, "pending"]))} />}
                {preview.attempts.map((a: any) => (
                  <div key={a.attempt} className="rounded-xl border border-line p-3 text-[12.5px]">
                    <div className="mb-1 text-ink">Draft {a.attempt}</div>
                    {(a.errors?.length ?? 0) === 0 ? <span className="text-brand-700">Passed validation</span> : (
                      <ul className="list-disc space-y-1 pl-4 text-rose-ink">{a.errors.map((e: string, i: number) => <li key={i}>{e}</li>)}</ul>
                    )}
                  </div>
                ))}
              </div>
            )}
            <div className="mt-6 border-t border-line pt-5">
              <Button className="w-full" busy={busy === "run"} disabled={!docs.length || goal.trim().length < 5} onClick={doRun} icon={<Play className="h-4 w-4" />}>
                Run assessment
              </Button>
              {!docs.length && <p className="mt-2 text-center text-[12.5px] text-muted">Select an application first.</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title="Free LLM keys" />
            <p className="text-[13px] leading-relaxed text-muted">
              Runs use the model configured in Settings. Keys for Groq or Google AI Studio are free and need no card. Free tiers are rate limited, so a full assessment can take up to a minute.
            </p>
            <Link href="/settings" className="mt-3 inline-block text-[13px] text-brand-700 underline-offset-2 hover:underline">Open language model settings</Link>
          </Card>
        </div>
      </div>
    </>
  );
}
