"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ChevronRight } from "lucide-react";
import { fmtDate } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Badge, Card, CardTitle, cn, Empty, ErrorNote, PageHeader, Spinner } from "@/components/ui";

type Group = { workflow_run: string; workflow: string; started_at: string; agents: string[]; status: string; tokens: number; latency_ms: number; models: string[] };
type Run = {
  id: number; agent: string; status: string; model: string | null; input_summary: string | null; output_summary: string | null;
  tool_trace: { tool: string; args: Record<string, unknown>; result: unknown; at: string }[];
  tokens_in: number; tokens_out: number; latency_ms: number; error: string | null; started_at: string;
};

const WF_LABEL: Record<string, string> = {
  document_extraction: "Document extraction", document_verification: "Verification → records → nutrition",
  visit_brief: "Discussion points for doctor", weekly_menu: "Weekly menu", daily: "Daily workflow", medicine_guidance: "Medicine guidance check",
};

export default function AgentsPage() {
  return <Suspense fallback={<Spinner />}><AgentsView /></Suspense>;
}

function AgentsView() {
  const groups = useApi<Group[]>("/api/agent-runs");
  const fromUrl = useSearchParams().get("run");
  const [picked, setSel] = useState<string | null>(null);
  // chosen run, else the one in the link (?run=…), else the newest
  const sel = picked ?? fromUrl ?? groups.data?.[0]?.workflow_run ?? null;
  const runs = useApi<Run[]>(sel ? `/api/agent-runs?workflow_run=${sel}` : null);

  return (
    <div>
      <PageHeader title="Agent activity" subtitle="Every workflow the Orchestrator ran, each agent step, the model used and every tool call." />
      <ErrorNote error={groups.error || runs.error} />
      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="max-h-[75vh] overflow-y-auto p-0 lg:col-span-2">
          {groups.loading && !groups.data ? <Spinner /> : !groups.data?.length ? <div className="p-4"><Empty>No runs yet.</Empty></div> : (
            <ul className="divide-y divide-line">{groups.data.map((g) => (
              <li key={g.workflow_run}>
                <button onClick={() => setSel(g.workflow_run)} className={cn("flex w-full items-center gap-2 px-4 py-3 text-left hover:bg-slate-50", sel === g.workflow_run && "bg-teal-soft/50")}>
                  <div className="min-w-0 flex-1">
                    <div className="font-medium text-navy">{WF_LABEL[g.workflow] ?? g.workflow}</div>
                    <div className="truncate text-xs text-muted">{fmtDate(g.started_at, true)} · {g.agents.join(" → ")}</div>
                  </div>
                  <Badge tone={g.status === "succeeded" ? "teal" : "red"}>{g.status}</Badge>
                  <ChevronRight className="h-4 w-4 text-muted" />
                </button>
              </li>
            ))}</ul>
          )}
        </Card>
        <div className="lg:col-span-3">
          {!sel ? <Empty>Select a run.</Empty> : runs.loading && !runs.data ? <Spinner /> : (
            <ol className="space-y-3">
              {runs.data?.map((r, i) => (
                <li key={r.id}>
                  <Card className="p-4">
                    <CardTitle className="mb-1" action={<div className="flex gap-1">
                      {r.model && <Badge tone="navy">{r.model}</Badge>}
                      <Badge tone={r.status === "succeeded" ? "teal" : r.status === "skipped" ? "slate" : "red"}>{r.status}</Badge></div>}>
                      <span className="text-sm">{i + 1}. {r.agent.replace("_", " ")} agent</span>
                    </CardTitle>
                    <div className="text-xs text-muted">{r.latency_ms} ms{r.tokens_in + r.tokens_out ? ` · ${r.tokens_in}+${r.tokens_out} tokens` : ""}{r.input_summary ? ` · ${r.input_summary}` : ""}</div>
                    {r.output_summary && <p className="mt-1 text-sm">{r.output_summary}</p>}
                    {r.error && <p className="mt-1 text-sm text-red-700">{r.error}</p>}
                    {!!r.tool_trace.length && (
                      <details className="mt-2" open={r.tool_trace.length <= 4}>
                        <summary className="cursor-pointer text-xs text-teal">{r.tool_trace.length} tool call(s)</summary>
                        <ul className="mt-2 space-y-1 font-mono text-xs">{r.tool_trace.map((t, j) => (
                          <li key={j} className="rounded bg-slate-50 p-1.5">
                            <span className="font-semibold text-navy">{t.tool}</span>({Object.entries(t.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")})
                            <div className="text-muted">→ {typeof t.result === "string" ? t.result : JSON.stringify(t.result)}</div>
                          </li>
                        ))}</ul>
                      </details>
                    )}
                  </Card>
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </div>
  );
}
