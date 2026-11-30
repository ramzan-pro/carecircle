"use client";
import Link from "next/link";
import { use, useState } from "react";
import { ArrowDown, ArrowUp, Download, Plus, Printer, X } from "lucide-react";
import { api, download, fmtDate } from "@/lib/api";
import type { FamilyHistoryItem, Point } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, Empty, ErrorNote, FlagBadge, Input, PageHeader, SourceBadge, Spinner } from "@/components/ui";

type Result = { id: number; test_name: string; value: string; unit: string | null; ref: string | null; flag: string; date: string | null;
  document_id: number | null; previous: { value: string; date: string } | null; trend: string | null };
type Brief = {
  id: number; member_id: number; version: number; created_at: string; points: Point[];
  validation: { issues: { problem: string; text: string }[] } | null;
  content: {
    overview?: string; disclaimer: string;
    member: { name: string; age: number; gender: string; blood_group: string; height_cm: number; weight_kg: number; measured_on: string;
      allergies: { allergen: string; severity: string }[]; conditions: { name: string; source: string }[]; is_synthetic: boolean };
    visit: { date: string | null; doctor: string | null; specialty: string | null; hospital: string | null };
    reason: { text: string | null; since: string | null };
    medications: { id: number; name: string; generic: string | null; strength: string | null; instructions: string | null; start_date: string | null;
      prescribed_by: string | null; source: string; document_id: number | null }[];
    results: Result[];
    previous_visits: { id: number; date: string; doctor: string | null; specialty: string | null; diagnosis: string | null; instructions: string | null }[];
    open_followups: { visit_id: number; follow_up_date: string; doctor: string | null }[];
    family_history: FamilyHistoryItem[];
    changes_since_last_visit: { since: string | null; new_results: number; new_medicines: string[]; stopped_medicines: string[]; new_documents: number };
  };
};

const RULE_LABEL: Record<string, string> = {
  symptoms: "Your symptoms", carried_forward: "Not discussed last time", open_follow_up: "Open follow-up", out_of_range_result: "Test result",
  result_change: "Result changed", medicine_problem: "Medicine problem", medicine_nutrient: "Medicine & food", other_doctor_medicines: "Other doctors' medicines",
  family_history: "Family history", preventive_due: "Routine check", user_added: "Added by you",
};

export default function BriefPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const b = useApi<Brief>(`/api/briefs/${id}`);
  const act = useAction();
  const [newPoint, setNewPoint] = useState("");
  if (b.loading && !b.data) return <Spinner />;
  if (!b.data) return <ErrorNote error={b.error} />;
  const c = b.data.content;
  const pts = b.data.points;

  const move = (i: number, d: -1 | 1) => act.run(async () => {
    const ids = pts.map((p) => p.id);
    const j = i + d;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    await api(`/api/briefs/${id}/reorder`, { method: "POST", json: { ids } });
    await b.reload();
  });

  return (
    <div>
      <PageHeader title={`Discussion Points for Doctor – ${c.member.name}`}
        subtitle={`${c.visit.specialty ?? "Doctor visit"}${c.visit.doctor ? ` · ${c.visit.doctor}` : ""}${c.visit.date ? ` · ${fmtDate(c.visit.date)}` : ""} · prepared ${fmtDate(b.data.created_at, true)}`}
        action={<div className="no-print flex gap-2">
          <Button variant="secondary" onClick={() => window.print()}><Printer className="h-4 w-4" /> Print</Button>
          <Button loading={act.busy} onClick={() => act.run(() => download(`/api/briefs/${id}/pdf`, `discussion-points-${c.member.name.replace(/\s+/g, "-")}.pdf`))}><Download className="h-4 w-4" /> Download to show the doctor</Button>
        </div>} />
      <ErrorNote error={act.error} />
      {c.member.is_synthetic && <div className="mb-3"><Badge tone="amber">Synthetic demo data</Badge></div>}
      {c.overview && <Card className="mb-4 bg-teal-soft/40"><p className="text-sm">{c.overview}</p></Card>}

      <Card className="mb-4">
        <CardTitle>Points to discuss</CardTitle>
        {!pts.length ? <Empty>No points found in the records. Add your own below.</Empty> : (
          <ol className="space-y-2">{pts.map((p, i) => (
            <li key={p.id} className="flex items-start gap-3 rounded-md border border-line p-3">
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy text-xs text-white">{i + 1}</span>
              <div className="flex-1">
                <div className="text-sm">{p.text}</div>
                <div className="mt-1 flex gap-1"><Badge tone={p.priority === 1 ? "amber" : "slate"}>{RULE_LABEL[p.origin_rule] ?? p.origin_rule}</Badge>
                  {p.discussed === true && <Badge tone="teal">Discussed</Badge>}{p.discussed === false && <Badge tone="red">Not discussed</Badge>}</div>
                {p.doctor_answer && <div className="mt-1 text-sm text-muted">Doctor: {p.doctor_answer}</div>}
              </div>
              <div className="no-print flex gap-1">
                <button aria-label="Move up" className="text-muted hover:text-navy" onClick={() => move(i, -1)}><ArrowUp className="h-4 w-4" /></button>
                <button aria-label="Move down" className="text-muted hover:text-navy" onClick={() => move(i, 1)}><ArrowDown className="h-4 w-4" /></button>
                <button aria-label="Remove" className="text-muted hover:text-red-700" onClick={() => act.run(async () => { await api(`/api/points/${p.id}`, { method: "PATCH", json: { removed: true } }); await b.reload(); })}><X className="h-4 w-4" /></button>
              </div>
            </li>
          ))}</ol>
        )}
        <form className="no-print mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (!newPoint.trim()) return; act.run(async () => {
          await api(`/api/briefs/${id}/points`, { method: "POST", json: { text: newPoint.trim() } }); setNewPoint(""); await b.reload(); }); }}>
          <Input value={newPoint} onChange={(e) => setNewPoint(e.target.value)} placeholder="Add your own question for the doctor" />
          <Button variant="secondary"><Plus className="h-4 w-4" /> Add</Button>
        </form>
        {!!b.data.validation?.issues.length && (
          <p className="mt-3 text-xs text-muted">{b.data.validation.issues.length} automatically generated item(s) were held back by the safety check.</p>
        )}
      </Card>

      <h2 className="mb-3 mt-2 text-lg font-semibold text-navy">Health details for the doctor</h2>
      <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
        <Card>
          <CardTitle>Basic health details</CardTitle>
          <dl className="grid grid-cols-2 gap-y-1.5 text-sm">
            <dt className="text-muted">Age / gender</dt><dd>{c.member.age} / {c.member.gender ?? "—"}</dd>
            <dt className="text-muted">Blood group</dt><dd>{c.member.blood_group ?? "—"}</dd>
            <dt className="text-muted">Height / weight</dt><dd>{c.member.height_cm ?? "—"} cm / {c.member.weight_kg ?? "—"} kg</dd>
            <dt className="text-muted">Allergies</dt><dd>{c.member.allergies.map((a) => `${a.allergen} (${a.severity})`).join(", ") || "None recorded"}</dd>
            <dt className="text-muted">Conditions</dt><dd className="space-x-1">{c.member.conditions.length ? c.member.conditions.map((x) => <span key={x.name}>{x.name} <SourceBadge source={x.source} /></span>) : "None recorded"}</dd>
          </dl>
          {c.reason.text && <p className="mt-3 text-sm"><b>Reason for visit:</b> {c.reason.text}{c.reason.since ? ` (since ${c.reason.since})` : ""}</p>}
        </Card>
        <Card>
          <CardTitle>Health problems in the family</CardTitle>
          {!c.family_history.length ? <Empty>None recorded.</Empty> : (
            <ul className="space-y-1.5 text-sm">{c.family_history.map((f, i) => (
              <li key={i}><b className="capitalize">{f.relationship}</b> – {f.condition}{f.onset_age ? ` (from age ${f.onset_age})` : ""} <Badge>{f.degree_label}</Badge></li>
            ))}</ul>
          )}
        </Card>
        <Card className="md:col-span-2">
          <CardTitle>Medicines currently taken</CardTitle>
          {!c.medications.length ? <Empty>None recorded.</Empty> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-sm"><thead><tr className="border-b border-line text-left text-xs text-muted"><th className="py-1.5">Medicine</th><th>Instructions as written</th><th>Since</th><th>Prescribed by</th><th>Source</th></tr></thead>
              <tbody>{c.medications.map((m) => (
                <tr key={m.id} className="border-b border-line"><td className="py-1.5"><b>{m.name}</b> {m.strength} {m.generic && <span className="text-muted">({m.generic})</span>}</td>
                  <td>{m.instructions ?? "—"}</td><td>{fmtDate(m.start_date)}</td><td>{m.prescribed_by ?? "—"}</td>
                  <td>{m.document_id ? <Link className="text-teal" href={`/documents/${m.document_id}`}>Prescription</Link> : <SourceBadge source={m.source} />}</td></tr>
              ))}</tbody></table></div>
          )}
        </Card>
        <Card className="md:col-span-2">
          <CardTitle>Recent test results</CardTitle>
          {!c.results.length ? <Empty>No results recorded for this specialty.</Empty> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[620px] text-sm"><thead><tr className="border-b border-line text-left text-xs text-muted"><th className="py-1.5">Test</th><th>Result</th><th>Printed range</th><th>Compared</th><th>Date</th><th>Previous</th><th>Source</th></tr></thead>
              <tbody>{c.results.map((r) => (
                <tr key={r.id} className="border-b border-line"><td className="py-1.5 font-medium">{r.test_name}</td><td>{r.value} {r.unit}</td><td>{r.ref ?? "—"}</td>
                  <td><FlagBadge flag={r.flag} /></td><td>{fmtDate(r.date)}</td>
                  <td>{r.previous ? `${r.previous.value} (${fmtDate(r.previous.date)})${r.trend ? ` ${r.trend === "up" ? "↑" : r.trend === "down" ? "↓" : "="}` : ""}` : "—"}</td>
                  <td>{r.document_id ? <Link className="text-teal" href={`/documents/${r.document_id}`}>Report</Link> : "—"}</td></tr>
              ))}</tbody></table></div>
          )}
        </Card>
        <Card>
          <CardTitle>Previous visits</CardTitle>
          {!c.previous_visits.length ? <Empty>None.</Empty> : (
            <ul className="space-y-2 text-sm">{c.previous_visits.map((v) => (
              <li key={v.id}><b>{fmtDate(v.date)}</b> · {v.doctor ?? "—"} ({v.specialty ?? "—"})<div className="text-muted">{v.diagnosis ? `Diagnosis: ${v.diagnosis}. ` : ""}{v.instructions ?? ""}</div></li>
            ))}</ul>
          )}
        </Card>
        <Card>
          <CardTitle>What&apos;s new since last visit</CardTitle>
          {c.changes_since_last_visit.since ? (
            <ul className="space-y-1 text-sm">
              <li>Since {fmtDate(c.changes_since_last_visit.since)}</li>
              <li>{c.changes_since_last_visit.new_results} new test result(s)</li>
              <li>New medicines: {c.changes_since_last_visit.new_medicines.join(", ") || "none"}</li>
              <li>Stopped medicines: {c.changes_since_last_visit.stopped_medicines.join(", ") || "none"}</li>
              <li>{c.changes_since_last_visit.new_documents} new document(s)</li>
            </ul>
          ) : <Empty>No earlier visit to compare with.</Empty>}
        </Card>
      </div>
      <p className="mt-6 text-xs text-muted">{c.disclaimer}</p>
    </div>
  );
}
