"use client";
import { ChevronDown, ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { pct } from "@/lib/format";
import { Badge, Card, CardHeader, cx } from "./ui";

/* eslint-disable @typescript-eslint/no-explicit-any */
export function Recommendation({ report }: { report: any }) {
  const decline = report.recommendation === "DECLINE";
  return (
    <div className="flex flex-wrap items-center gap-3">
      <span className={cx("inline-flex items-center gap-2 rounded-xl px-4 py-2 text-[16px] font-normal", decline ? "bg-rose-soft text-rose-ink" : "bg-brand-100 text-brand-800")}>
        {decline ? <ShieldAlert className="h-[18px] w-[18px]" /> : <ShieldCheck className="h-[18px] w-[18px]" />}
        {report.recommendation}
      </span>
      {report.risk_level && <Badge tone={report.risk_level === "HIGH" ? "red" : report.risk_level === "MEDIUM" ? "amber" : "green"}>{report.risk_level} risk</Badge>}
      <Badge tone="outline">confidence {pct(report.confidence)}</Badge>
      {report.needs_human_review && <Badge tone="amber">needs human review</Badge>}
    </div>
  );
}

function Claim({ c, i }: { c: any; i: number }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-xl border border-line bg-white">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-start gap-3 px-4 py-3 text-left">
        <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-100 text-[11px] text-brand-800">{i + 1}</span>
        <span className="flex-1 text-[14px] leading-relaxed text-ink">{c.text}</span>
        {c.linked ? <Badge tone="green">traced</Badge> : <Badge tone="amber">no source</Badge>}
        <ChevronDown className={cx("mt-1 h-4 w-4 shrink-0 text-muted transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-1.5 border-t border-line bg-brand-50/50 px-4 py-3 text-[12.5px]">
          {c.sources?.length ? (
            c.sources.map((s: any) => (
              <div key={s.fact_id} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <Badge tone="outline">{String(s.agent).replace(/_/g, " ")}</Badge>
                <span className="text-muted">via</span>
                <Badge tone="outline">{String(s.tool).replace(/_/g, " ")}</Badge>
                <code className="font-mono text-[12px] text-muted">{s.fact_id} = {JSON.stringify(s.value)}</code>
              </div>
            ))
          ) : (
            <div className="text-muted">This claim cites no evidence that a tool or document produced, so it cannot be verified.</div>
          )}
        </div>
      )}
    </li>
  );
}

export default function ReportView({ report, audit }: { report: any; audit: any }) {
  return (
    <Card>
      <CardHeader title="Explainable risk report" hint="Every claim links to the agent and tool that produced its evidence. Open a claim to see the source." />
      <Recommendation report={report} />
      <p className="mt-5 text-[14.5px] leading-relaxed text-ink">{report.executive_summary}</p>
      <h3 className="mb-2.5 mt-6 text-[13px] text-muted">Claims and evidence</h3>
      <ul className="space-y-2">{report.claims?.map((c: any, i: number) => <Claim key={i} c={c} i={i} />)}</ul>
      {(report.key_risks?.length > 0 || report.mitigants?.length > 0) && (
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <div>
            <h3 className="mb-2 text-[13px] text-muted">Key risks</h3>
            <ul className="space-y-1.5 text-[13.5px]">{report.key_risks.length ? report.key_risks.map((x: string, i: number) => <li key={i} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-ink/60" />{x}</li>) : <li className="text-muted">None reported</li>}</ul>
          </div>
          <div>
            <h3 className="mb-2 text-[13px] text-muted">Mitigants</h3>
            <ul className="space-y-1.5 text-[13.5px]">{report.mitigants.length ? report.mitigants.map((x: string, i: number) => <li key={i} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" />{x}</li>) : <li className="text-muted">None reported</li>}</ul>
          </div>
        </div>
      )}
      {audit && (
        <div className="mt-6 grid grid-cols-2 gap-3 rounded-xl bg-brand-50 p-4 text-[13px] sm:grid-cols-4">
          <Mini label="Claims traced" value={`${audit.claims_linked}/${audit.claims_total}`} />
          <Mini label="Explainability" value={pct(audit.explainability)} />
          <Mini label="Numbers checked" value={String(audit.numbers_total)} />
          <Mini label="Unsupported numbers" value={String(audit.numbers_unsupported)} warn={audit.numbers_unsupported > 0} />
        </div>
      )}
    </Card>
  );
}

function Mini({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div>
      <div className="text-muted">{label}</div>
      <div className={cx("mt-0.5 text-[18px]", warn ? "text-rose-ink" : "text-ink")}>{value}</div>
    </div>
  );
}
