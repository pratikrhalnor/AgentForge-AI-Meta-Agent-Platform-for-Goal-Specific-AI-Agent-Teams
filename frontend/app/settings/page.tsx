"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { CircleCheck, KeyRound, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Button, Card, CardHeader, ErrorNote, Field, Input, PageHeader, Segmented, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";

function ProviderCard({ name, label, link, info, onSaved }: { name: "groq" | "gemini"; label: string; link: string; info: any; onSaved: () => void }) {
  const [key, setKey] = useState("");
  const [model, setModel] = useState(info.model);
  const [models, setModels] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => setModel(info.model), [info.model]);

  async function save() {
    setBusy("save"); setMsg(null);
    try {
      await api.saveSettings({ [`${name}_key`]: key || undefined, [`${name}_model`]: model });
      setKey(""); setMsg({ ok: true, text: "Saved for this session." }); onSaved();
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    setBusy("");
  }
  async function fetchModels() {
    setBusy("models"); setMsg(null);
    try { if (key) await api.saveSettings({ [`${name}_key`]: key }); setModels((await api.models(name)).models); onSaved(); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    setBusy("");
  }
  return (
    <Card>
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-3"><span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-100 text-brand-700"><KeyRound className="h-[17px] w-[17px]" /></span><div className="text-[15px] text-ink">{label}</div></div>
        {info.has_key ? <Badge tone="green"><CircleCheck className="h-3.5 w-3.5" />key {info.key_hint}</Badge> : <Badge tone="gray">no key</Badge>}
      </div>
      <div className="space-y-4">
        <Field label="API key" hint={<>Free, no card. Get one at <a className="text-brand-700 underline underline-offset-2" href={link} target="_blank" rel="noreferrer">{link.replace("https://", "")}</a>. Held in server memory only; put it in backend/.env to keep it.</>}>
          <Input type="password" autoComplete="off" placeholder={info.has_key ? "Replace key" : "Paste key"} value={key} onChange={(e) => setKey(e.target.value)} />
        </Field>
        <Field label="Model" hint="Free-tier model names change. Use “List my models” to see what your key can call.">
          <Input list={`${name}-models`} value={model} onChange={(e) => setModel(e.target.value)} />
          <datalist id={`${name}-models`}>{models.map((m) => <option key={m} value={m} />)}</datalist>
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" busy={busy === "save"} onClick={save}>Save</Button>
          <Button size="sm" variant="soft" busy={busy === "models"} disabled={!key && !info.has_key} onClick={fetchModels}>List my models{models.length ? ` (${models.length})` : ""}</Button>
          {msg && <span className={`text-[13px] ${msg.ok ? "text-brand-700" : "text-rose-ink"}`}>{msg.text}</span>}
        </div>
      </div>
    </Card>
  );
}

export default function SettingsPage() {
  const { data, error, loading, reload } = useApi(() => api.settings(), []);
  const [test, setTest] = useState<any>(null);
  const [testing, setTesting] = useState(false);
  if (error) return <ErrorNote message={error} />;
  if (loading || !data) return <Spinner label="Loading" />;

  async function setProvider(p: string) { await api.saveSettings({ provider: p }); reload(); setTest(null); }
  async function runTest() { setTesting(true); setTest(await api.testLlm()); setTesting(false); }

  return (
    <>
      <PageHeader title="Language model" subtitle="AgentForge talks to free LLM APIs through their OpenAI-compatible endpoints. One model is used for everything in a run, so comparisons stay fair." />
      <Card className="mb-6">
        <CardHeader title="Provider" hint="Auto uses Groq if a Groq key is set, otherwise Gemini, otherwise the offline simulation." />
        <Segmented value={data.provider_setting} onChange={setProvider} options={[
          { value: "auto", label: "Auto", hint: "Best available key" },
          { value: "groq", label: "Groq", hint: "Fast open models" },
          { value: "gemini", label: "Gemini", hint: "Google AI Studio" },
          { value: "mock", label: "Offline simulation", hint: "No model, workflow check only" },
        ]} />
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <span className="text-[13.5px] text-muted">Active now:</span>
          <Badge tone={data.simulated ? "amber" : "green"}>{data.simulated ? "Offline simulation" : `${data.provider} · ${data.model}`}</Badge>
          <Button size="sm" variant="soft" busy={testing} onClick={runTest} icon={<Zap className="h-4 w-4" />}>Test connection</Button>
          {test && (test.ok ? <span className="text-[13px] text-brand-700">Connected · {test.latency_s}s</span> : <span className="text-[13px] text-rose-ink">{test.message}</span>)}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <ProviderCard name="groq" label="Groq" link="https://console.groq.com/keys" info={data.groq} onSaved={reload} />
        <ProviderCard name="gemini" label="Google Gemini" link="https://aistudio.google.com/apikey" info={data.gemini} onSaved={reload} />
      </div>

      <Card className="mt-6">
        <CardHeader title="Run behaviour" />
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Temperature" hint="Low keeps repeated runs comparable."><Input type="number" step="0.05" min={0} max={1} defaultValue={data.temperature} onBlur={(e) => api.saveSettings({ temperature: Number(e.target.value) }).then(reload)} /></Field>
          <Field label="Parallel LLM calls" hint="Keep at 1–2 on free tiers to avoid rate limits."><Input type="number" min={1} max={8} defaultValue={data.concurrency} onBlur={(e) => api.saveSettings({ concurrency: Number(e.target.value) }).then(reload)} /></Field>
        </div>
      </Card>
    </>
  );
}
