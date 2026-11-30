"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckCircle2, ClipboardList, Plus } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { runJob } from "@/lib/jobs";
import type { Member, Point, Specialty, Visit } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Select, Spinner, Textarea } from "@/components/ui";

export default function VisitsPage() {
  const visits = useApi<Visit[]>("/api/visits");
  const members = useApi<Member[]>("/api/members");
  const specs = useApi<Specialty[]>("/api/specialties");
  const act = useAction();
  const [add, setAdd] = useState(false);
  const [complete, setComplete] = useState<Visit | null>(null);
  const router = useRouter();
  if (visits.loading && !visits.data) return <Spinner />;
  const upcoming = (visits.data ?? []).filter((v) => v.status === "upcoming").reverse();
  const past = (visits.data ?? []).filter((v) => v.status !== "upcoming");

  const prepare = (v: Visit) => act.run(async () => {
    const r = await runJob<{ brief_id: number }>("/api/briefs/prepare", { member_id: v.member_id, visit_id: v.id });
    router.push(`/briefs/${r.brief_id}`);
  });

  const row = (v: Visit) => (
    <Card key={v.id} className="flex flex-wrap items-start gap-4">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <b className="text-navy">{v.member_name}</b><Badge tone="teal">{v.specialty ?? "Doctor"}</Badge>
          {v.status === "completed" && <Badge>Completed</Badge>}
          {v.follow_up_date && !v.follow_up_done && <Badge tone="amber">Follow-up {fmtDate(v.follow_up_date)}</Badge>}
        </div>
        <div className="text-sm text-muted">{fmtDate(v.visit_date)}{v.doctor_name ? ` · ${v.doctor_name}` : ""}{v.hospital ? ` · ${v.hospital}` : ""}</div>
        {v.reason && <div className="mt-1 text-sm">Reason: {v.reason}{v.symptoms_since ? ` (since ${v.symptoms_since})` : ""}</div>}
        {v.diagnosis && <div className="mt-1 text-sm">Documented diagnosis: {v.diagnosis}</div>}
        {v.instructions && <div className="text-sm text-muted">Instructions: {v.instructions}</div>}
      </div>
      <div className="flex flex-wrap gap-2">
        {v.brief_id ? <Link href={`/briefs/${v.brief_id}`}><Button size="sm" variant="secondary"><ClipboardList className="h-4 w-4" /> Discussion points</Button></Link>
          : v.status === "upcoming" && <Button size="sm" loading={act.busy} onClick={() => prepare(v)}><ClipboardList className="h-4 w-4" /> Prepare discussion points</Button>}
        {v.status === "upcoming" && <Button size="sm" variant="secondary" onClick={() => setComplete(v)}><CheckCircle2 className="h-4 w-4" /> After the visit</Button>}
      </div>
    </Card>
  );

  return (
    <div>
      <PageHeader title="Doctor visits" subtitle="Plan visits, prepare discussion points beforehand, and record what the doctor said afterwards."
        action={<Button onClick={() => setAdd(true)}><Plus className="h-4 w-4" /> Add visit</Button>} />
      <ErrorNote error={visits.error || act.error} />
      <h2 className="mb-2 font-semibold text-navy">Upcoming</h2>
      <div className="mb-6 space-y-3">{upcoming.length ? upcoming.map(row) : <Empty>No upcoming visits.</Empty>}</div>
      <h2 className="mb-2 font-semibold text-navy">Past visits</h2>
      <div className="space-y-3">{past.length ? past.map(row) : <Empty>No past visits recorded.</Empty>}</div>
      <AddVisit open={add} onClose={() => setAdd(false)} members={members.data ?? []} specs={specs.data ?? []} onSaved={visits.reload} />
      {complete && <CompleteVisit v={complete} onClose={() => setComplete(null)} onSaved={visits.reload} />}
    </div>
  );
}

function AddVisit({ open, onClose, members, specs, onSaved }: { open: boolean; onClose: () => void; members: Member[]; specs: Specialty[]; onSaved: () => void }) {
  const empty = { member_id: "", visit_date: "", doctor_name: "", specialty_id: "", hospital: "", reason: "", symptoms_since: "" };
  const [f, setF] = useState(empty);
  const { busy, error, run } = useAction();
  return (
    <Modal open={open} onClose={onClose} title="Add a doctor visit">
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api("/api/visits", { method: "POST", json: { ...f, member_id: Number(f.member_id), specialty_id: f.specialty_id ? Number(f.specialty_id) : null,
          // date only: stored as midday local time so the day never shifts across time zones
          visit_date: new Date(`${f.visit_date}T12:00:00`).toISOString(), doctor_name: f.doctor_name || null, hospital: f.hospital || null, reason: f.reason || null, symptoms_since: f.symptoms_since || null } });
        setF(empty); onSaved(); onClose();
      }); }}>
        <Field label="Family member"><Select required value={f.member_id} onChange={(e) => setF({ ...f, member_id: e.target.value })}><option value="">Select…</option>{members.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}</Select></Field>
        <Field label="Visit date"><Input type="date" required value={f.visit_date} onChange={(e) => setF({ ...f, visit_date: e.target.value })} /></Field>
        <Field label="Doctor specialty"><Select value={f.specialty_id} onChange={(e) => setF({ ...f, specialty_id: e.target.value })}><option value="">Select…</option>{specs.map((s) => <option key={s.id} value={s.id}>{s.category} – {s.name}</option>)}</Select></Field>
        <Field label="Doctor name"><Input value={f.doctor_name} onChange={(e) => setF({ ...f, doctor_name: e.target.value })} /></Field>
        <Field label="Hospital / clinic" className="col-span-2"><Input value={f.hospital} onChange={(e) => setF({ ...f, hospital: e.target.value })} /></Field>
        <Field label="Reason / symptoms to raise" className="col-span-2"><Textarea value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field>
        <Field label="Since when"><Input value={f.symptoms_since} onChange={(e) => setF({ ...f, symptoms_since: e.target.value })} placeholder="e.g. 2 weeks" /></Field>
        <div className="col-span-2"><ErrorNote error={error} /></div>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save visit</Button></div>
      </form>
    </Modal>
  );
}

function CompleteVisit({ v, onClose, onSaved }: { v: Visit; onClose: () => void; onSaved: () => void }) {
  const detail = useApi<Visit & { points: Point[] }>(`/api/visits/${v.id}`);
  const [f, setF] = useState({ diagnosis: "", instructions: "", follow_up_date: "", notes: "" });
  const [pts, setPts] = useState<Record<number, { discussed: boolean | null; doctor_answer: string }>>({});
  const { busy, error, run } = useAction();
  const points = detail.data?.points ?? [];
  return (
    <Modal open onClose={onClose} wide title={`After the visit – ${v.member_name}`}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api(`/api/visits/${v.id}/complete`, { method: "POST", json: {
          diagnosis: f.diagnosis || null, instructions: f.instructions || null, follow_up_date: f.follow_up_date || null, notes: f.notes || null,
          points: points.map((p) => ({ id: p.id, discussed: pts[p.id]?.discussed ?? false, doctor_answer: pts[p.id]?.doctor_answer || null })) } });
        onSaved(); onClose();
      }); }}>
        {points.length > 0 && (
          <div>
            <div className="mb-2 text-sm font-semibold text-navy">Discussion points – tick the ones you discussed</div>
            <p className="mb-2 text-xs text-muted">Points not discussed will be added again for the next doctor visit.</p>
            <ul className="space-y-2">{points.map((p) => (
              <li key={p.id} className="rounded-md border border-line p-2 text-sm">
                <div className="flex items-start gap-2">
                  <input type="checkbox" className="mt-1" checked={!!pts[p.id]?.discussed}
                    onChange={(e) => setPts({ ...pts, [p.id]: { discussed: e.target.checked, doctor_answer: pts[p.id]?.doctor_answer ?? "" } })} />
                  <span className="flex-1">{p.text}</span>
                </div>
                {pts[p.id]?.discussed && <Input className="mt-2 h-8" placeholder="Doctor's answer or instruction (optional)" value={pts[p.id]?.doctor_answer ?? ""}
                  onChange={(e) => setPts({ ...pts, [p.id]: { discussed: true, doctor_answer: e.target.value } })} />}
              </li>
            ))}</ul>
          </div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Diagnosis (only as the doctor documented it)" className="col-span-2"><Input value={f.diagnosis} onChange={(e) => setF({ ...f, diagnosis: e.target.value })} /></Field>
          <Field label="Doctor's instructions" className="col-span-2"><Textarea value={f.instructions} onChange={(e) => setF({ ...f, instructions: e.target.value })} /></Field>
          <Field label="Follow-up date"><Input type="date" value={f.follow_up_date} onChange={(e) => setF({ ...f, follow_up_date: e.target.value })} /></Field>
          <Field label="Notes"><Input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
        </div>
        <p className="text-sm text-muted">Got a new prescription or report? <Link className="text-teal" href={`/documents?member=${v.member_id}&visit=${v.id}`}>Upload it here</Link> after saving.</p>
        <ErrorNote error={error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save visit outcome</Button></div>
      </form>
    </Modal>
  );
}
