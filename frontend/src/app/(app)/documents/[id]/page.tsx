"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, Plus, RefreshCw, Trash2 } from "lucide-react";
import { api, apiHref, fmtDate } from "@/lib/api";
import type { Doc, Extraction, Member } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, cn, ErrorNote, Field, FlagBadge, Input, PageHeader, Select, Spinner } from "@/components/ui";
import { MedicineReview } from "@/components/MedicineReview";

const low = (c?: number) => c !== undefined && c < 0.7;

export default function DocumentReview({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const d = useApi<Doc>(`/api/documents/${id}`);
  const members = useApi<Member[]>("/api/members");
  // the user's edits; until they change something, show what the Document Agent extracted
  const [edits, setX] = useState<Extraction | null>(null);
  const [pickedMember, setMemberId] = useState<number | null>(null);
  const [result, setResult] = useState<{ created: { lab_results: number[]; medications: number[]; conditions: number[] }; recommendation_ids: number[]; workflow_run: string } | null>(null);
  const act = useAction();
  const extracted = d.data?.extraction ? (d.data.extraction.verified_payload ?? d.data.extraction.payload) : null;
  const x = edits ?? extracted;
  const memberId = pickedMember ?? d.data?.member_id ?? null;

  useEffect(() => {
    if (d.data?.status !== "extracting") return;
    const t = setInterval(d.reload, 2000);
    return () => clearInterval(t);
  }, [d.data?.status, d.reload]);

  if (d.loading && !d.data) return <Spinner />;
  if (!d.data) return <ErrorNote error={d.error} />;
  const doc = d.data;
  const verified = doc.status === "verified";
  const upd = (patch: Partial<Extraction>) => setX((p) => {
    const cur = p ?? extracted;
    return cur ? { ...cur, ...patch } : cur;
  });

  return (
    <div>
      <PageHeader title={doc.filename} subtitle={`Uploaded ${fmtDate(doc.uploaded_at, true)}${doc.extraction?.model ? ` · read by ${doc.extraction.model}` : ""}`}
        action={<div className="flex gap-2">
          {doc.file_url && <a href={apiHref(doc.file_url)} target="_blank" rel="noreferrer"><Button variant="secondary"><ExternalLink className="h-4 w-4" /> Open original</Button></a>}
          {doc.status !== "extracting" && <Button variant="secondary" loading={act.busy} onClick={() => act.run(async () => {
            if (verified && !confirm("Read this document again? When you save the new reading, it replaces the medicines and results saved from this document.")) return;
            await api(`/api/documents/${id}/extract`, { method: "POST" }); setX(null); setResult(null); d.reload();
          })}><RefreshCw className="h-4 w-4" /> Read again</Button>}
        </div>} />
      <ErrorNote error={act.error} />
      {doc.status === "extracting" && <Spinner label="The Document Intelligence Agent is reading this document…" />}
      {result && (
        <Card className="mb-4 border-teal bg-teal-soft/40">
          <div className="flex items-start gap-2"><CheckCircle2 className="h-5 w-5 text-teal" /><div className="text-sm">
            Saved to the medical history: {result.created.lab_results.length} result(s), {result.created.medications.length} medicine(s), {result.created.conditions.length} documented diagnosis(es).
            {result.recommendation_ids.length > 0 && <> The Nutrition Agent prepared {result.recommendation_ids.length} food suggestion(s) — <Link className="text-teal" href={`/members/${memberId}`}>see the member&apos;s profile</Link>.</>}
            {" "}<Link className="text-teal" href={`/agents?run=${result.workflow_run}`}>See what the agents did</Link>.
          </div></div>
        </Card>
      )}
      {x && (
        <div className="space-y-4">
          {!!x.warnings?.length && (
            <Card className="border-amber-200 bg-amber-soft">
              <div className="mb-1 text-sm font-semibold text-amber-900">Please check before saving</div>
              <ul className="space-y-1 text-sm text-amber-900">{x.warnings.map((w, i) => <li key={i} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />{w}</li>)}</ul>
            </Card>
          )}
          {!!x.notes?.length && (
            <details className="rounded-md border border-line bg-white px-4 py-2 text-sm">
              <summary className="cursor-pointer text-muted">Other notes about this document ({x.notes.length})</summary>
              <ul className="mt-2 list-disc space-y-0.5 pl-5 text-muted">{x.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
            </details>
          )}
          <Card>
            <CardTitle action={<Badge tone={x.overall_confidence >= 0.8 ? "teal" : "amber"}>Confidence {Math.round((x.overall_confidence ?? 0) * 100)}%</Badge>}>Document details</CardTitle>
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="This record belongs to"><Select disabled={verified} value={memberId ?? ""} onChange={(e) => setMemberId(Number(e.target.value))}>
                {members.data?.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}</Select></Field>
              <Field label="Document type"><Select disabled={verified} value={x.document_type} onChange={(e) => upd({ document_type: e.target.value })}>
                {["prescription", "lab_report", "imaging", "other"].map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}</Select></Field>
              <Field label="Document date"><Input disabled={verified} type="date" value={x.document_date ?? ""} onChange={(e) => upd({ document_date: e.target.value || null })} /></Field>
              <Field label="Patient name on document"><Input disabled={verified} value={x.patient_name ?? ""} onChange={(e) => upd({ patient_name: e.target.value })} /></Field>
              <Field label="Doctor"><Input disabled={verified} value={x.doctor_name ?? ""} onChange={(e) => upd({ doctor_name: e.target.value })} /></Field>
              <Field label="Hospital / lab"><Input disabled={verified} value={x.hospital ?? ""} onChange={(e) => upd({ hospital: e.target.value })} /></Field>
            </div>
          </Card>

          <Card>
            <CardTitle action={!verified && <Button size="sm" variant="secondary" onClick={() => upd({ medications: [...x.medications, { name_as_written: "", strength: "", dosage_instructions: "", generic_name: null }] })}><Plus className="h-3.5 w-3.5" /> Add</Button>}>Medicines (exactly as written)</CardTitle>
            {!x.medications.length ? <p className="text-sm text-muted">None found.</p> : x.medications.map((m, i) => (
              <MedicineReview key={i} m={m} index={i} disabled={verified}
                onChange={(next) => { const a = [...x.medications]; a[i] = next; upd({ medications: a }); }}
                onRemove={() => upd({ medications: x.medications.filter((_, j) => j !== i) })} />
            ))}
            <p className="text-xs text-muted">Handwritten medicines are read several times (including zoomed-in crops) and compared with the medicine list. Generic names come from that list — confirm or correct them so food guidance can be checked.</p>
          </Card>

          <Card>
            <CardTitle action={!verified && <Button size="sm" variant="secondary" onClick={() => upd({ lab_results: [...x.lab_results, { test_name: "", value: "", unit: "", reference_range: "" }] })}><Plus className="h-3.5 w-3.5" /> Add</Button>}>Test results</CardTitle>
            {!x.lab_results.length ? <p className="text-sm text-muted">None found.</p> : x.lab_results.map((r, i) => (
              <div key={i} className={cn("mb-2 grid items-center gap-2 rounded-md border p-2 md:grid-cols-12", low(r.confidence) ? "border-amber-300 bg-amber-soft/50" : "border-line")}>
                <Input disabled={verified} className="md:col-span-4" value={r.test_name} placeholder="Test" onChange={(e) => { const a = [...x.lab_results]; a[i] = { ...r, test_name: e.target.value }; upd({ lab_results: a }); }} />
                <Input disabled={verified} className="md:col-span-2" value={r.value} placeholder="Value" onChange={(e) => { const a = [...x.lab_results]; a[i] = { ...r, value: e.target.value }; upd({ lab_results: a }); }} />
                <Input disabled={verified} className="md:col-span-2" value={r.unit ?? ""} placeholder="Unit" onChange={(e) => { const a = [...x.lab_results]; a[i] = { ...r, unit: e.target.value }; upd({ lab_results: a }); }} />
                <Input disabled={verified} className="md:col-span-2" value={r.reference_range ?? ""} placeholder="Printed range" onChange={(e) => { const a = [...x.lab_results]; a[i] = { ...r, reference_range: e.target.value }; upd({ lab_results: a }); }} />
                <div className="md:col-span-1">{r.flag && <FlagBadge flag={r.flag} />}</div>
                {!verified && <button type="button" className="text-muted hover:text-red-700 md:col-span-1" aria-label="Remove" onClick={() => upd({ lab_results: x.lab_results.filter((_, j) => j !== i) })}><Trash2 className="h-4 w-4" /></button>}
              </div>
            ))}
          </Card>

          {(!!x.vitals?.length || !verified) && (
            <Card>
              <CardTitle action={!verified && <Button size="sm" variant="secondary" onClick={() => upd({ vitals: [...(x.vitals ?? []), { name: "", value: "", unit: "" }] })}><Plus className="h-3.5 w-3.5" /> Add</Button>}>Vital signs</CardTitle>
              {!x.vitals?.length ? <p className="text-sm text-muted">None found.</p> : x.vitals.map((v, i) => (
                <div key={i} className="mb-2 grid grid-cols-12 items-center gap-2">
                  <Input disabled={verified} className="col-span-5" value={v.name} placeholder="e.g. BP" onChange={(e) => { const a = [...x.vitals!]; a[i] = { ...v, name: e.target.value }; upd({ vitals: a }); }} />
                  <Input disabled={verified} className="col-span-3" value={v.value} placeholder="110/75" onChange={(e) => { const a = [...x.vitals!]; a[i] = { ...v, value: e.target.value }; upd({ vitals: a }); }} />
                  <Input disabled={verified} className="col-span-3" value={v.unit ?? ""} placeholder="mmHg" onChange={(e) => { const a = [...x.vitals!]; a[i] = { ...v, unit: e.target.value }; upd({ vitals: a }); }} />
                  {!verified && <button type="button" className="col-span-1 text-muted hover:text-red-700" aria-label="Remove" onClick={() => upd({ vitals: x.vitals!.filter((_, j) => j !== i) })}><Trash2 className="h-4 w-4" /></button>}
                </div>
              ))}
            </Card>
          )}

          <Card>
            <CardTitle>Diagnosis, instructions and follow-up</CardTitle>
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Diagnosis written by the doctor (leave empty if none is written)">
                <Input disabled={verified} value={x.diagnoses.map((dx) => dx.text).join("; ")} onChange={(e) => upd({ diagnoses: e.target.value.split(";").map((t) => t.trim()).filter(Boolean).map((text) => ({ text })) })} /></Field>
              <Field label="Follow-up date"><Input disabled={verified} type="date" value={x.follow_up_date ?? ""} onChange={(e) => upd({ follow_up_date: e.target.value || null })} /></Field>
              <Field label="Instructions / advice" className="md:col-span-2"><Input disabled={verified} value={x.instructions ?? ""} onChange={(e) => upd({ instructions: e.target.value || null })} /></Field>
            </div>
          </Card>

          {!verified && !result && (
            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="danger" onClick={() => act.run(async () => { if (!confirm("Discard this extraction? Nothing will be saved.")) return; await api(`/api/documents/${id}/reject`, { method: "POST" }); d.reload(); })}>Discard</Button>
              <Button loading={act.busy} onClick={() => act.run(async () => {
                const r = await api<typeof result>(`/api/documents/${id}/verify`, { method: "POST", json: { ...x, member_id: memberId } });
                setResult(r); await d.reload();
              })}><CheckCircle2 className="h-4 w-4" /> I checked this — save to history</Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
