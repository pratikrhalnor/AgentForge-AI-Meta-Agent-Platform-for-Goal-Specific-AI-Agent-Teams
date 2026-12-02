"use client";
import { BookOpen, Database, FlaskConical, History, LayoutDashboard, Settings, Sparkles, TriangleAlert, Waypoints } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Badge, cx } from "./ui";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/assess", label: "New assessment", icon: Sparkles },
  { href: "/runs", label: "Runs", icon: History },
  { href: "/evaluation", label: "Evaluation", icon: FlaskConical },
  { href: "/datasets", label: "Datasets", icon: Database },
  { href: "/catalogue", label: "Catalogue", icon: BookOpen },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { data: health, error } = useApi(() => api.health(), [path], 15000);
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col border-r border-line bg-white px-4 py-5 md:flex">
        <Link href="/" className="mb-8 flex items-center gap-3 px-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
            <Waypoints className="h-[18px] w-[18px]" />
          </span>
          <span>
            <span className="block text-[16px] leading-none text-ink font-normal">AgentForge</span>
            <span className="mt-1 block text-[11.5px] leading-none text-muted">Financial risk agent teams</span>
          </span>
        </Link>
        <nav className="flex flex-1 flex-col gap-1">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cx(
                "flex items-center gap-3 rounded-xl px-3 py-2.5 text-[14px] transition",
                active(href) ? "bg-brand-50 text-brand-800 font-normal" : "text-muted hover:bg-brand-50/70 hover:text-ink",
              )}
            >
              <Icon className={cx("h-[17px] w-[17px]", active(href) ? "text-brand-600" : "text-[#8aa093]")} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="rounded-xl bg-brand-50 p-3.5 text-[12.5px] leading-relaxed text-muted">
          Decision support only. AgentForge never makes real lending decisions and uses public or synthetic data.
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-line bg-white/85 px-6 backdrop-blur md:px-10">
          <div />
          {error ? (
            <Badge tone="red">API offline</Badge>
          ) : health ? (
            <Link href="/settings" title="Change model in Settings">
              <Badge tone={health.simulated ? "amber" : "green"}>
                <span className={cx("h-1.5 w-1.5 rounded-full", health.simulated ? "bg-amber-ink" : "bg-brand-600")} />
                {health.simulated ? "Offline simulation" : `${health.provider} · ${health.model}`}
              </Badge>
            </Link>
          ) : null}
        </header>
        {health?.simulated && (
          <div className="flex items-center gap-2.5 border-b border-[#f1e2bd] bg-amber-soft px-6 py-2.5 text-[13px] text-amber-ink md:px-10">
            <TriangleAlert className="h-4 w-4 shrink-0" />
            <span>
              Offline simulation: a deterministic stand-in answers instead of a language model. It is for checking the workflow only.
              Add a free Groq or Gemini key in <Link href="/settings" className="underline underline-offset-2">Settings</Link> for real results.
            </span>
          </div>
        )}
        <main className="mx-auto w-full max-w-[1180px] flex-1 px-6 py-9 md:px-10">{children}</main>
      </div>
    </div>
  );
}
