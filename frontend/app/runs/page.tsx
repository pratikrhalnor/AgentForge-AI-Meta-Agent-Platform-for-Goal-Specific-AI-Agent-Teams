"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { ago, secs, usd } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Spinner, statusTone, Td, Th } from "@/components/ui";

export default function Runs() {
  const { data, error, loading } = useApi(() => api.runs(), [], 4000);
  return (
    <>
      <PageHeader title="Runs" subtitle="Every assessment with the team that ran it, the decision, cost and time." actions={<Link href="/assess"><Button>New assessment</Button></Link>} />
      {error && <ErrorNote message={error} />}
      {loading ? <Spinner label="Loading runs" /> : !data?.length ? (
        <Empty title="No runs yet" hint="Start an assessment to see it here." action={<Link href="/assess"><Button>New assessment</Button></Link>} />
      ) : (
        <Card pad={false} className="overflow-hidden">
          <table className="w-full">
            <thead><tr className="border-b border-line bg-brand-50/50"><Th>System</Th><Th>Application</Th><Th>Decision</Th><Th>Outcome</Th><Th>Time</Th><Th>Cost</Th><Th>Model</Th><Th>When</Th></tr></thead>
            <tbody>
              {data.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0 hover:bg-brand-50/40">
                  <Td><Link href={`/runs/${r.id}`} className="text-brand-700">{r.label}</Link></Td>
                  <Td className="font-mono text-[12.5px] text-muted">{r.application_id ?? "custom"}</Td>
                  <Td>{r.decision ? <Badge tone={r.decision.recommendation === "DECLINE" ? "red" : "green"}>{r.decision.recommendation}</Badge> : <Badge tone={statusTone(r.status)}>{r.status}</Badge>}</Td>
                  <Td>{r.correct == null ? <span className="text-muted">–</span> : <Badge tone={r.correct ? "green" : "red"}>{r.correct ? "correct" : "incorrect"}</Badge>}</Td>
                  <Td className="text-muted">{secs(r.metrics?.seconds)}</Td>
                  <Td className="text-muted">{usd(r.metrics?.notional_cost_usd)}</Td>
                  <Td className="text-[12.5px] text-muted">{r.simulated ? "offline" : r.model}</Td>
                  <Td className="text-muted">{ago(r.created)}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
