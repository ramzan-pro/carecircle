"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { FileText, Loader2, Upload } from "lucide-react";
import { api, fmtDate, shrinkImage } from "@/lib/api";
import type { Doc, Member, Visit } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, Empty, ErrorNote, Field, PageHeader, Select, Spinner } from "@/components/ui";

const STATUS: Record<string, { label: string; tone: "slate" | "teal" | "amber" | "red" }> = {
  extracting: { label: "AI reading…", tone: "slate" }, needs_review: { label: "Needs your check", tone: "amber" },
  verified: { label: "Verified", tone: "teal" }, failed: { label: "Failed / rejected", tone: "red" }, uploaded: { label: "Uploaded", tone: "slate" },
};

type Sample = { name: string; label: string; suggested_member: string };

function SampleDocuments({ members, onUploaded }: { members: Member[]; onUploaded: () => void }) {
  const samples = useApi<Sample[]>("/api/documents/samples");
  const act = useAction();
  const [doing, setDoing] = useState<string | null>(null);
  if (!samples.data?.length) return null;
  const memberFor = (s: Sample) => members.find((m) => m.full_name === s.suggested_member) ?? members[0];
  return (
    <Card className="mb-6 border-dashed">
      <CardTitle>No document at hand? Try a sample</CardTitle>
      <p className="mb-3 text-sm text-muted">Made-up documents (not real patients). The agents read them exactly like a real upload.</p>
      <div className="flex flex-wrap gap-2">
        {samples.data.map((s) => {
          const m = memberFor(s);
          return (
            <Button key={s.name} size="sm" variant="secondary" disabled={!m} loading={act.busy && doing === s.name}
              onClick={() => { setDoing(s.name); act.run(async () => {
                await api("/api/documents/sample", { method: "POST", json: { name: s.name, member_id: m!.id } });
                onUploaded();
              }); }}>
              <FileText className="h-4 w-4" /> {s.label}{m ? ` · ${m.full_name}` : ""}
            </Button>
          );
        })}
      </div>
      <div className="mt-2"><ErrorNote error={act.error} /></div>
    </Card>
  );
}

export default function DocumentsPage() {
  return <Suspense fallback={<Spinner />}><DocumentsView /></Suspense>;
}

function DocumentsView() {
  const docs = useApi<Doc[]>("/api/documents");
  const members = useApi<Member[]>("/api/members");
  const visits = useApi<Visit[]>("/api/visits");
  const q = useSearchParams(); // "Upload it here" after a visit links with ?member=…&visit=…
  const [memberId, setMemberId] = useState(q.get("member") ?? "");
  const [visitId, setVisitId] = useState(q.get("visit") ?? "");
  const fileRef = useRef<HTMLInputElement>(null);
  const { busy, error, run } = useAction();

  // poll while anything is still being read
  const extracting = docs.data?.some((d) => d.status === "extracting");
  useEffect(() => {
    if (!extracting) return;
    const t = setInterval(docs.reload, 2500);
    return () => clearInterval(t);
  }, [extracting, docs.reload]);

  const memberName = (id: number) => members.data?.find((m) => m.id === id)?.full_name ?? "—";
  const memberVisits = (visits.data ?? []).filter((v) => String(v.member_id) === memberId);

  return (
    <div>
      <PageHeader title="Documents" subtitle="Upload prescriptions and test reports. The Document Agent reads them; you check and confirm before anything is saved to the history." />
      <Card className="mb-6">
        <CardTitle>Upload a document</CardTitle>
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); const file = fileRef.current?.files?.[0]; if (!file) return;
          run(async () => {
            const fd = new FormData();
            fd.append("member_id", memberId);
            if (visitId) fd.append("visit_id", visitId);
            fd.append("file", await shrinkImage(file)); // big phone photos are shrunk before upload
            await api("/api/documents", { method: "POST", body: fd });
            if (fileRef.current) fileRef.current.value = "";
            await docs.reload();
          }); }}>
          <Field label="Family member"><Select required value={memberId} onChange={(e) => { setMemberId(e.target.value); setVisitId(""); }}>
            <option value="">Select…</option>{members.data?.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}</Select></Field>
          <Field label="Doctor visit (optional)"><Select value={visitId} onChange={(e) => setVisitId(e.target.value)}>
            <option value="">Not linked</option>{memberVisits.map((v) => <option key={v.id} value={v.id}>{fmtDate(v.visit_date)} – {v.specialty ?? "Doctor"}</option>)}</Select></Field>
          <Field label="File (PDF, JPG, PNG)"><input ref={fileRef} required type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/*"
            className="block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-teal-soft file:px-3 file:py-2 file:text-teal" /></Field>
          <div className="flex items-end"><Button className="w-full" loading={busy}><Upload className="h-4 w-4" /> Upload</Button></div>
        </form>
        <div className="mt-2"><ErrorNote error={error} /></div>
        <p className="mt-2 text-xs text-muted">Files are stored privately and opened only through short-lived links. Use synthetic documents for demos.</p>
      </Card>
      <SampleDocuments members={members.data ?? []} onUploaded={docs.reload} />

      {docs.loading && !docs.data ? <Spinner /> : !docs.data?.length ? <Empty>No documents yet.</Empty> : (
        <Card className="p-0">
          <ul className="divide-y divide-line">{docs.data.map((d) => (
            <li key={d.id}><Link href={`/documents/${d.id}`} className="flex flex-wrap items-center gap-3 px-5 py-3 hover:bg-slate-50">
              <FileText className="h-5 w-5 text-muted" />
              <div className="min-w-0 flex-1"><div className="truncate font-medium text-navy">{d.filename}</div>
                <div className="text-xs text-muted">{memberName(d.member_id)} · {d.doc_type.replace("_", " ")} · {fmtDate(d.uploaded_at, true)}</div></div>
              {d.is_synthetic && <Badge tone="amber">Synthetic</Badge>}
              <Badge tone={STATUS[d.status]?.tone ?? "slate"}>{d.status === "extracting" && <Loader2 className="mr-1 h-3 w-3 animate-spin" />}{STATUS[d.status]?.label ?? d.status}</Badge>
            </Link></li>
          ))}</ul>
        </Card>
      )}
    </div>
  );
}
