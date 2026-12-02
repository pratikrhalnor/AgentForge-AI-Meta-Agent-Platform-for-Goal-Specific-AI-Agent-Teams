"use client";
import { Database, FileUp } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, ErrorNote, Field, Input, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";

export default function Datasets() {
  const { data, loading, reload } = useApi(() => api.datasets(), []);
  const [path, setPath] = useState("");
  const [nDev, setNDev] = useState(60);
  const [nTest, setNTest] = useState(24);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function imp() {
    setBusy(true); setMsg(null);
    try {
      const r = await api.importHomeCredit({ path, n_dev: nDev, n_test: nTest });
      setMsg({ ok: true, text: `Imported ${r.dev} dev and ${r.test} test applications.` });
      reload();
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    setBusy(false);
  }

  return (
    <>
      <PageHeader title="Datasets" subtitle="Applications are rendered into four text documents (application form, identity proof, credit bureau summary, income summary). Splits are class-balanced; tune on dev, report on test." />
      {loading ? <Spinner label="Loading" /> : (
        <div className="grid gap-5 md:grid-cols-2">
          {data?.map((d) => (
            <Card key={d.name}>
              <div className="mb-3 flex items-center gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-100 text-brand-700"><Database className="h-[18px] w-[18px]" /></span>
                <div><div className="text-[15px] text-ink">{d.title}</div><Badge tone={d.synthetic ? "gray" : "green"} className="mt-1">{d.synthetic ? "synthetic" : "real outcomes"}</Badge></div>
              </div>
              <p className="text-[13.5px] leading-relaxed text-muted">{d.description}</p>
              <div className="mt-4 grid grid-cols-2 gap-3">
                {(["dev", "test"] as const).map((s) => (
                  <div key={s} className="rounded-xl bg-brand-50 p-3.5">
                    <div className="text-[12.5px] text-muted">{s === "dev" ? "Dev split" : "Test split (held out)"}</div>
                    <div className="mt-1 text-[22px] font-light">{d[s].n}</div>
                    <div className="text-[12px] text-muted">{d[s].defaults} defaulters · {d[s].n - d[s].defaults} repayers</div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Card className="mt-6">
        <CardHeader title="Import the real Home Credit benchmark" hint="Download application_train.csv from the Kaggle “Home Credit Default Risk” competition onto this machine, then enter its path." />
        <div className="grid gap-4 md:grid-cols-4">
          <div className="md:col-span-2"><Field label="Path to application_train.csv"><Input placeholder="/home/you/data/application_train.csv" value={path} onChange={(e) => setPath(e.target.value)} /></Field></div>
          <Field label="Dev size"><Input type="number" min={4} max={400} value={nDev} onChange={(e) => setNDev(Number(e.target.value))} /></Field>
          <Field label="Test size"><Input type="number" min={4} max={200} value={nTest} onChange={(e) => setNTest(Number(e.target.value))} /></Field>
        </div>
        <div className="mt-4 flex items-center gap-4">
          <Button busy={busy} disabled={!path.trim()} onClick={imp} icon={<FileUp className="h-4 w-4" />}>Import</Button>
          {msg && (msg.ok ? <span className="text-[13.5px] text-brand-700">{msg.text}</span> : <ErrorNote message={msg.text} />)}
        </div>
        <ul className="mt-5 space-y-1.5 text-[12.5px] leading-relaxed text-muted">
          <li>Gender and other protected columns are never read.</li>
          <li>Credit score is a proxy: 300 + 550 × the mean of EXT_SOURCE_1/2/3. Home Credit has no bureau delinquencies, existing debt, KYC or stated-versus-verified income, so those fields are neutral and the KYC and fraud agents will rarely fire. State this in the paper.</li>
          <li>Loan term is estimated as credit ÷ annuity (months).</li>
        </ul>
      </Card>
    </>
  );
}
