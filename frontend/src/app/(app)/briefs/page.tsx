"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ClipboardList } from "lucide-react";
import { fmtDate } from "@/lib/api";
import { runJob } from "@/lib/jobs";
import type { Member, Specialty, Visit } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, Empty, ErrorNote, Field, Input, PageHeader, Select, Spinner } from "@/components/ui";

type BriefRow = { id: number; member: string; member_id: number; specialty: string | null; visit_date: string | null; version: number; created_at: string };

export default function BriefsPage() {
  return <Suspense fallback={<Spinner />}><BriefsView /></Suspense>;
}

function BriefsView() {
  const briefs = useApi<BriefRow[]>("/api/briefs");
  const members = useApi<Member[]>("/api/members");
  const specs = useApi<Specialty[]>("/api/specialties");
  const visits = useApi<Visit[]>("/api/visits");
  const memberFromUrl = useSearchParams().get("member") ?? ""; // from "Prepare discussion points" on a profile
  const [f, setF] = useState({ member_id: memberFromUrl, visit_id: "", specialty_id: "", doctor_name: "" });
  const { busy, error, run } = useAction();
  const router = useRouter();

  const memberVisits = (visits.data ?? []).filter((v) => String(v.member_id) === f.member_id && v.status === "upcoming");

  return (
    <div>
      <PageHeader title="Discussion Points for Doctor" subtitle="Before a doctor visit, get a list of points to discuss, based on the member's records, medicines and family health history." />
      <div className="grid gap-4 md:grid-cols-5">
        <Card className="md:col-span-2">
          <CardTitle>Prepare discussion points for a doctor visit</CardTitle>
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
            const r = await runJob<{ brief_id: number }>("/api/briefs/prepare", {
              member_id: Number(f.member_id), visit_id: f.visit_id ? Number(f.visit_id) : null,
              specialty_id: f.specialty_id ? Number(f.specialty_id) : null, doctor_name: f.doctor_name || null });
            router.push(`/briefs/${r.brief_id}`);
          }); }}>
            <Field label="Family member"><Select required value={f.member_id} onChange={(e) => setF({ ...f, member_id: e.target.value, visit_id: "" })}>
              <option value="">Select…</option>{members.data?.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}</Select></Field>
            {memberVisits.length > 0 && (
              <Field label="Upcoming visit (optional)"><Select value={f.visit_id} onChange={(e) => setF({ ...f, visit_id: e.target.value })}>
                <option value="">Not linked to a saved visit</option>{memberVisits.map((v) => <option key={v.id} value={v.id}>{fmtDate(v.visit_date)} – {v.specialty ?? "Doctor"} {v.doctor_name ?? ""}</option>)}</Select></Field>
            )}
            {!f.visit_id && <>
              <Field label="Doctor specialty"><Select value={f.specialty_id} onChange={(e) => setF({ ...f, specialty_id: e.target.value })}>
                <option value="">Any / general</option>{specs.data?.map((s) => <option key={s.id} value={s.id}>{s.category} – {s.name}</option>)}</Select></Field>
              <Field label="Doctor name (optional)"><Input value={f.doctor_name} onChange={(e) => setF({ ...f, doctor_name: e.target.value })} /></Field>
            </>}
            <ErrorNote error={error} />
            <Button className="w-full" loading={busy}><ClipboardList className="h-4 w-4" /> Prepare discussion points</Button>
            {busy && <p className="text-xs text-muted">Agents are reading records, the family tree and medicines…</p>}
          </form>
        </Card>
        <Card className="md:col-span-3">
          <CardTitle>Recently prepared</CardTitle>
          {briefs.loading ? <Spinner /> : !briefs.data?.length ? <Empty>Nothing prepared yet.</Empty> : (
            <ul className="divide-y divide-line">{briefs.data.map((b) => (
              <li key={b.id}><Link href={`/briefs/${b.id}`} className="flex items-center gap-3 py-3 hover:bg-slate-50">
                <div className="flex-1"><div className="font-medium text-navy">{b.member} · {b.specialty ?? "General"}</div>
                  <div className="text-xs text-muted">{b.visit_date ? `Visit ${fmtDate(b.visit_date)} · ` : ""}prepared {fmtDate(b.created_at, true)}</div></div>
                {b.version > 1 && <Badge>v{b.version}</Badge>}
              </Link></li>
            ))}</ul>
          )}
        </Card>
      </div>
    </div>
  );
}
