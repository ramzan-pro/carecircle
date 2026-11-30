"use client";
import Link from "next/link";
import { use, useState } from "react";
import { ClipboardList, Pill, Plus, Trash2 } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import type { FamilyHistoryItem, LabResult, MedGuidance, Medication, Member, Recommendation } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import {
  Badge, Button, Card, CardTitle, cn, Empty, ErrorNote, Field, FlagBadge, Input, Modal, PageHeader, Select, SourceBadge, Spinner, Textarea,
} from "@/components/ui";
import { GuidanceCard, RecommendationCard } from "@/components/Nutrition";
import { AddConditionModal } from "@/components/AddConditionModal";

type Detail = Member & { medications: Medication[]; lab_results: LabResult[]; family_history: FamilyHistoryItem[]; recommendations: Recommendation[] };
type Event = { type: string; date: string; id: number; status: string; title: string; detail: string | null };
const TABS = ["Overview", "Medicines", "Results", "Food suggestions", "Timeline"] as const;

export default function MemberPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const d = useApi<Detail>(`/api/members/${id}`);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  if (d.loading && !d.data) return <Spinner />;
  if (!d.data) return <ErrorNote error={d.error} />;
  const m = d.data;
  return (
    <div>
      <PageHeader title={m.full_name}
        subtitle={`${m.relationship_label} · ${m.age ?? "?"} years · ${m.gender ?? "—"} · blood group ${m.blood_group ?? "—"}`}
        action={<Link href={`/briefs?member=${m.id}`}><Button><ClipboardList className="h-4 w-4" /> Prepare discussion points for doctor</Button></Link>} />
      <div className="mb-5 flex flex-wrap gap-1 border-b border-line">
        {TABS.map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm", tab === t ? "border-teal font-semibold text-teal" : "border-transparent text-muted hover:text-navy")}>{t}</button>
        ))}
      </div>
      {tab === "Overview" && <Overview m={m} reload={d.reload} />}
      {tab === "Medicines" && <Medicines m={m} reload={d.reload} />}
      {tab === "Results" && <Results m={m} />}
      {tab === "Food suggestions" && <Food m={m} reload={d.reload} />}
      {tab === "Timeline" && <Timeline id={m.id} />}
    </div>
  );
}

function Overview({ m, reload }: { m: Detail; reload: () => void }) {
  const act = useAction();
  const [edit, setEdit] = useState(false);
  const [cond, setCond] = useState(false);
  const [allergy, setAllergy] = useState(false);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card>
        <CardTitle action={<Button size="sm" variant="secondary" onClick={() => setEdit(true)}>Edit</Button>}>Profile</CardTitle>
        <dl className="grid grid-cols-2 gap-y-2 text-sm">
          <dt className="text-muted">Date of birth</dt><dd>{fmtDate(m.date_of_birth)}</dd>
          <dt className="text-muted">Height / weight</dt><dd>{m.height_cm ?? "—"} cm / {m.weight_kg ?? "—"} kg {m.measured_on && <span className="text-xs text-muted">({fmtDate(m.measured_on)})</span>}</dd>
          <dt className="text-muted">Diet</dt><dd>{m.diet_type.replace("_", "-")}{m.restrictions.length ? ` · ${m.restrictions.join(", ")}` : ""}{m.organic_preference ? " · prefers organic" : ""}</dd>
          <dt className="text-muted">Emergency contact</dt><dd>{m.emergency_contact ?? "—"}</dd>
          <dt className="text-muted">Lives in household</dt><dd>{m.lives_in_household ? "Yes (included in weekly menu)" : "No"}</dd>
        </dl>
      </Card>
      <Card>
        <CardTitle action={<Button size="sm" variant="secondary" onClick={() => setCond(true)}><Plus className="h-3.5 w-3.5" /> Add</Button>}>Existing conditions</CardTitle>
        {!m.conditions.length ? <Empty>None recorded.</Empty> : (
          <ul className="space-y-2 text-sm">{m.conditions.map((c) => (
            <li key={c.id} className="flex items-center gap-2"><span className="flex-1">{c.name}</span><SourceBadge source={c.source} />
              <button className="text-muted hover:text-red-700" aria-label="Remove" onClick={() => act.run(async () => { await api(`/api/conditions/${c.id}`, { method: "DELETE" }); reload(); })}><Trash2 className="h-3.5 w-3.5" /></button></li>
          ))}</ul>
        )}
      </Card>
      <Card>
        <CardTitle action={<Button size="sm" variant="secondary" onClick={() => setAllergy(true)}><Plus className="h-3.5 w-3.5" /> Add</Button>}>Allergies</CardTitle>
        {!m.allergies.length ? <Empty>None recorded.</Empty> : (
          <ul className="space-y-2 text-sm">{m.allergies.map((a) => (
            <li key={a.id} className="flex items-center gap-2"><span className="flex-1"><b>{a.allergen}</b> <span className="text-muted">({a.category}{a.reaction ? `, ${a.reaction}` : ""})</span></span>
              <Badge tone={a.severity === "severe" ? "red" : "amber"}>{a.severity}</Badge>
              <button className="text-muted hover:text-red-700" aria-label="Remove" onClick={() => act.run(async () => { await api(`/api/allergies/${a.id}`, { method: "DELETE" }); reload(); })}><Trash2 className="h-3.5 w-3.5" /></button></li>
          ))}</ul>
        )}
      </Card>
      <Card>
        <CardTitle>Family medical history</CardTitle>
        {!m.family_history.length ? <Empty>No conditions recorded among blood relatives. Add them on the <Link className="text-teal" href="/family">family tree</Link>.</Empty> : (
          <ul className="space-y-2 text-sm">{m.family_history.map((f, i) => (
            <li key={i} className="flex flex-wrap items-center gap-2"><b className="capitalize">{f.relationship}</b><span className="text-muted">({f.person_name})</span>
              <span>– {f.condition}{f.onset_age ? `, from age ${f.onset_age}` : ""}</span><Badge>{f.degree_label}</Badge></li>
          ))}</ul>
        )}
        <p className="mt-3 text-xs text-muted">Shown as context for doctor visits, not as a prediction.</p>
      </Card>
      <ErrorNote error={act.error} />
      <EditMember m={m} open={edit} onClose={() => setEdit(false)} onSaved={reload} />
      <AddConditionModal personKey={cond ? m.person_key : null} name={m.full_name} onClose={() => setCond(false)} onSaved={reload} />
      <AddAllergy memberId={m.id} open={allergy} onClose={() => setAllergy(false)} onSaved={reload} />
    </div>
  );
}

function EditMember({ m, open, onClose, onSaved }: { m: Detail; open: boolean; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ height_cm: m.height_cm ?? "", weight_kg: m.weight_kg ?? "", blood_group: m.blood_group ?? "", emergency_contact: m.emergency_contact ?? "",
    diet_type: m.diet_type, restrictions: m.restrictions.join(", "), organic_preference: m.organic_preference, lives_in_household: m.lives_in_household });
  const { busy, error, run } = useAction();
  return (
    <Modal open={open} onClose={onClose} title="Edit profile">
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api(`/api/members/${m.id}`, { method: "PATCH", json: { ...f, height_cm: f.height_cm === "" ? null : Number(f.height_cm), weight_kg: f.weight_kg === "" ? null : Number(f.weight_kg),
          measured_on: new Date().toISOString().slice(0, 10), blood_group: f.blood_group || null,
          restrictions: f.restrictions.split(",").map((x) => x.trim()).filter(Boolean) } });
        onSaved(); onClose();
      }); }}>
        <Field label="Height (cm)"><Input type="number" value={f.height_cm} onChange={(e) => setF({ ...f, height_cm: e.target.value })} /></Field>
        <Field label="Weight (kg)"><Input type="number" value={f.weight_kg} onChange={(e) => setF({ ...f, weight_kg: e.target.value })} /></Field>
        <Field label="Blood group"><Input value={f.blood_group} onChange={(e) => setF({ ...f, blood_group: e.target.value })} /></Field>
        <Field label="Diet"><Select value={f.diet_type} onChange={(e) => setF({ ...f, diet_type: e.target.value })}><option value="non_vegetarian">Non-vegetarian</option><option value="eggetarian">Vegetarian + eggs</option><option value="vegetarian">Vegetarian</option></Select></Field>
        <Field label="Food restrictions" hint='Comma separated, e.g. "halal, no beef"' className="col-span-2"><Input value={f.restrictions} onChange={(e) => setF({ ...f, restrictions: e.target.value })} /></Field>
        <Field label="Emergency contact" className="col-span-2"><Input value={f.emergency_contact} onChange={(e) => setF({ ...f, emergency_contact: e.target.value })} /></Field>
        <label className="col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={f.organic_preference} onChange={(e) => setF({ ...f, organic_preference: e.target.checked })} /> Prefers organic food (a preference only)</label>
        <label className="col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={f.lives_in_household} onChange={(e) => setF({ ...f, lives_in_household: e.target.checked })} /> Lives in the household (include in weekly menu)</label>
        <div className="col-span-2"><ErrorNote error={error} /></div>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save</Button></div>
      </form>
    </Modal>
  );
}

function AddAllergy({ memberId, open, onClose, onSaved }: { memberId: number; open: boolean; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ allergen: "", category: "food", severity: "moderate", reaction: "" });
  const { busy, error, run } = useAction();
  return (
    <Modal open={open} onClose={onClose} title="Add allergy">
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api(`/api/members/${memberId}/allergies`, { method: "POST", json: { ...f, reaction: f.reaction || null } });
        setF({ allergen: "", category: "food", severity: "moderate", reaction: "" }); onSaved(); onClose();
      }); }}>
        <Field label="Allergen" className="col-span-2"><Input required value={f.allergen} onChange={(e) => setF({ ...f, allergen: e.target.value })} placeholder="e.g. Peanuts, Milk, Penicillin" /></Field>
        <Field label="Type"><Select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}><option value="food">Food</option><option value="medicine">Medicine</option><option value="other">Other</option></Select></Field>
        <Field label="Severity"><Select value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}><option value="mild">Mild</option><option value="moderate">Moderate</option><option value="severe">Severe</option></Select></Field>
        <Field label="Reaction (optional)" className="col-span-2"><Input value={f.reaction} onChange={(e) => setF({ ...f, reaction: e.target.value })} /></Field>
        <div className="col-span-2"><ErrorNote error={error} /></div>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save</Button></div>
      </form>
    </Modal>
  );
}

function Medicines({ m, reload }: { m: Detail; reload: () => void }) {
  const g = useApi<MedGuidance[]>(`/api/members/${m.id}/medicine-guidance`);
  const act = useAction();
  const [add, setAdd] = useState(false);
  const [note, setNote] = useState<Medication | null>(null);
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle action={<Button size="sm" onClick={() => setAdd(true)}><Plus className="h-3.5 w-3.5" /> Add medicine</Button>}>Medicines (as recorded)</CardTitle>
        {!m.medications.length ? <Empty>No medicines yet. Upload a prescription or add one by hand.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="py-2">Medicine</th><th>Instructions (exactly as written)</th><th>Since</th><th>Reminder times</th><th>Source</th><th /></tr></thead>
              <tbody>{m.medications.map((x) => (
                <tr key={x.id} className={cn("border-b border-line align-top", !x.active && "opacity-50")}>
                  <td className="py-2"><b>{x.name_as_written}</b> {x.strength}<div className="text-xs text-muted">{x.generic_name ? `generic: ${x.generic_name}` : "generic name unknown"}{x.prescribed_by ? ` · ${x.prescribed_by}` : ""}</div>
                    {x.user_notes && <div className="mt-1 text-xs text-amber-800">Problem logged: {x.user_notes}</div>}</td>
                  <td className="py-2">
                    <div className={/[؀-ۿ]/.test(x.dosage_instructions ?? "") ? "urdu text-right" : ""}>{x.dosage_instructions ?? "—"}</div>
                    {x.instructions_english && x.instructions_english !== x.dosage_instructions && <div className="text-xs text-muted">English: {x.instructions_english}</div>}
                    {x.duration && <div className="text-xs text-muted">Duration: {x.duration}</div>}
                  </td>
                  <td className="py-2">{fmtDate(x.start_date)}{x.end_date ? ` → ${fmtDate(x.end_date)}` : ""}</td>
                  <td className="py-2">
                    <Input className="h-8 w-32" defaultValue={x.reminder_times.join(", ")} placeholder="08:00, 20:00"
                      onBlur={(e) => act.run(async () => { await api(`/api/medications/${x.id}`, { method: "PATCH", json: { reminder_times: e.target.value.split(",").map((s) => s.trim()).filter((s) => /^\d{2}:\d{2}$/.test(s)) } }); })} />
                  </td>
                  <td className="py-2"><SourceBadge source={x.source} /></td>
                  <td className="space-x-2 whitespace-nowrap py-2 text-xs">
                    <button className="text-teal" onClick={() => setNote(x)}>Log a problem</button>
                    {x.active && <button className="text-muted" onClick={() => act.run(async () => {
                      if (!confirm("Mark as no longer taken? Only do this if your doctor stopped it.")) return;
                      await api(`/api/medications/${x.id}`, { method: "PATCH", json: { active: false, end_date: new Date().toISOString().slice(0, 10) } }); reload(); g.reload();
                    })}>Mark stopped</button>}
                  </td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
        <p className="mt-2 text-xs text-muted">Reminders use only the times you enter. The app never changes doses or schedules.</p>
        <ErrorNote error={act.error} />
      </Card>
      <div>
        <h2 className="mb-2 flex items-center gap-2 font-semibold text-navy"><Pill className="h-4 w-4" /> Medicine-based nutrient guidance</h2>
        {g.loading ? <Spinner /> : !g.data?.length ? <Empty>No active medicines.</Empty> : <div className="space-y-3">{g.data.map((x, i) => <GuidanceCard key={i} g={x} />)}</div>}
      </div>
      <AddMedicine memberId={m.id} open={add} onClose={() => setAdd(false)} onSaved={() => { reload(); g.reload(); }} />
      <Modal open={!!note} onClose={() => setNote(null)} title={`Log a problem with ${note?.name_as_written}`}>
        <NoteForm med={note} onDone={() => { setNote(null); reload(); }} />
      </Modal>
    </div>
  );
}

function NoteForm({ med, onDone }: { med: Medication | null; onDone: () => void }) {
  const [t, setT] = useState(med?.user_notes ?? "");
  const { busy, error, run } = useAction();
  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => { await api(`/api/medications/${med!.id}`, { method: "PATCH", json: { user_notes: t || null } }); onDone(); }); }}>
      <Textarea value={t} onChange={(e) => setT(e.target.value)} placeholder="e.g. Dizzy when standing up quickly, since last week" />
      <p className="text-xs text-muted">This will be added to the discussion points for the next doctor visit.</p>
      <ErrorNote error={error} />
      <div className="flex justify-end"><Button loading={busy}>Save</Button></div>
    </form>
  );
}

function AddMedicine({ memberId, open, onClose, onSaved }: { memberId: number; open: boolean; onClose: () => void; onSaved: () => void }) {
  const empty = { name_as_written: "", generic_name: "", strength: "", dosage_instructions: "", start_date: "", prescribed_by: "", reminder_times: "" };
  const [f, setF] = useState(empty);
  const { busy, error, run } = useAction();
  return (
    <Modal open={open} onClose={onClose} title="Add a medicine">
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api(`/api/members/${memberId}/medications`, { method: "POST", json: { ...f, generic_name: f.generic_name || null, strength: f.strength || null,
          dosage_instructions: f.dosage_instructions || null, start_date: f.start_date || null, prescribed_by: f.prescribed_by || null,
          reminder_times: f.reminder_times.split(",").map((s) => s.trim()).filter((s) => /^\d{2}:\d{2}$/.test(s)) } });
        setF(empty); onSaved(); onClose();
      }); }}>
        <Field label="Name as on the prescription"><Input required value={f.name_as_written} onChange={(e) => setF({ ...f, name_as_written: e.target.value })} /></Field>
        <Field label="Generic name (optional)" hint="Looked up automatically if left empty"><Input value={f.generic_name} onChange={(e) => setF({ ...f, generic_name: e.target.value })} /></Field>
        <Field label="Strength"><Input value={f.strength} onChange={(e) => setF({ ...f, strength: e.target.value })} placeholder="500 mg" /></Field>
        <Field label="Started on"><Input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
        <Field label="Instructions exactly as written" className="col-span-2"><Input value={f.dosage_instructions} onChange={(e) => setF({ ...f, dosage_instructions: e.target.value })} /></Field>
        <Field label="Prescribed by"><Input value={f.prescribed_by} onChange={(e) => setF({ ...f, prescribed_by: e.target.value })} /></Field>
        <Field label="Reminder times" hint="Comma separated, e.g. 08:00, 20:00"><Input value={f.reminder_times} onChange={(e) => setF({ ...f, reminder_times: e.target.value })} /></Field>
        <div className="col-span-2"><ErrorNote error={error} /></div>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save</Button></div>
      </form>
    </Modal>
  );
}

function Results({ m }: { m: Detail }) {
  return (
    <Card>
      <CardTitle action={<Link href="/documents" className="text-sm text-teal">Upload a report</Link>}>Test results</CardTitle>
      {!m.lab_results.length ? <Empty>No verified results yet.</Empty> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="py-2">Test</th><th>Result</th><th>Printed range</th><th>Compared with range</th><th>Date</th><th>Source</th></tr></thead>
            <tbody>{m.lab_results.map((r) => (
              <tr key={r.id} className="border-b border-line">
                <td className="py-2 font-medium">{r.test_name}</td><td>{r.value_text} {r.unit}</td><td>{r.ref_text ?? "—"}</td>
                <td><FlagBadge flag={r.flag} /></td><td>{fmtDate(r.taken_on)}</td>
                <td>{r.document_id ? <Link className="text-teal" href={`/documents/${r.document_id}`}>Report</Link> : <SourceBadge source={r.source} />}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-muted">Results are compared only with the range printed on the report. Ask your doctor what a result means for you.</p>
    </Card>
  );
}

function Food({ m, reload }: { m: Detail; reload: () => void }) {
  const act = useAction();
  if (!m.recommendations.length) return <Empty>No food suggestions yet. They appear after a verified test result or prescription.</Empty>;
  return (
    <div className="space-y-3">
      {m.recommendations.map((r) => <RecommendationCard key={r.id} r={r} onDismiss={() => act.run(async () => { await api(`/api/recommendations/${r.id}/dismiss`, { method: "POST" }); reload(); })} />)}
    </div>
  );
}

function Timeline({ id }: { id: number }) {
  const t = useApi<Event[]>(`/api/members/${id}/timeline`);
  if (t.loading) return <Spinner />;
  if (!t.data?.length) return <Empty>Nothing recorded yet.</Empty>;
  const link = (e: Event) => e.type === "document" ? `/documents/${e.id}` : e.type === "visit" ? `/visits` : null;
  return (
    <Card>
      <ol className="relative ml-2 border-l border-line">
        {t.data.map((e, i) => (
          <li key={i} className="mb-4 ml-4">
            <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border border-white bg-teal" />
            <div className="text-xs text-muted">{fmtDate(e.date)} · {e.type}</div>
            <div className="font-medium text-navy">{link(e) ? <Link href={link(e)!}>{e.title}</Link> : e.title}</div>
            {e.detail && <div className="text-sm text-muted">{e.detail}</div>}
          </li>
        ))}
      </ol>
    </Card>
  );
}
