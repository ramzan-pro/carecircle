"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Plus, Trash2, UserPlus, Users } from "lucide-react";
import { api } from "@/lib/api";
import type { Member } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, Empty, ErrorNote, Field, Input, Modal, PageHeader, Select, Spinner } from "@/components/ui";
import { AddConditionModal } from "@/components/AddConditionModal";

type Tree = {
  people: { key: string; name: string; gender: string | null; is_member: boolean; is_living: boolean; conditions: string[] }[];
  edges: { id: number; kind: "parent" | "spouse"; from: string; to: string }[];
};

function generations(t: Tree): Map<string, number> {
  const gen = new Map<string, number>();
  const parents = new Map<string, string[]>();
  t.edges.filter((e) => e.kind === "parent").forEach((e) => parents.set(e.to, [...(parents.get(e.to) ?? []), e.from]));
  const depth = (k: string, seen = new Set<string>()): number => {
    if (gen.has(k)) return gen.get(k)!;
    if (seen.has(k)) return 0;
    seen.add(k);
    const ps = parents.get(k) ?? [];
    const g = ps.length ? Math.max(...ps.map((p) => depth(p, seen))) + 1 : 0;
    gen.set(k, g);
    return g;
  };
  t.people.forEach((p) => depth(p.key));
  // spouses share the deeper generation
  for (let i = 0; i < 3; i++)
    t.edges.filter((e) => e.kind === "spouse").forEach((e) => {
      const g = Math.max(gen.get(e.from) ?? 0, gen.get(e.to) ?? 0);
      gen.set(e.from, g);
      gen.set(e.to, g);
    });
  return gen;
}

export default function FamilyPage() {
  const members = useApi<Member[]>("/api/members");
  const tree = useApi<Tree>("/api/tree");
  const act = useAction();
  const [addMember, setAddMember] = useState(false);
  const [addRelative, setAddRelative] = useState(false);
  const [addEdge, setAddEdge] = useState(false);
  const [condFor, setCondFor] = useState<string | null>(null);

  const reloadAll = async () => { await Promise.all([members.reload(), tree.reload()]); };
  const people = tree.data?.people ?? [];
  const nameOf = (k: string) => people.find((p) => p.key === k)?.name ?? k;
  const rows = useMemo(() => {
    if (!tree.data) return [];
    const g = generations(tree.data);
    const max = Math.max(0, ...g.values());
    return Array.from({ length: max + 1 }, (_, i) => tree.data!.people.filter((p) => (g.get(p.key) ?? 0) === i));
  }, [tree.data]);

  if (members.loading && !members.data) return <Spinner />;

  return (
    <div>
      <PageHeader title="Family & family tree" subtitle="Each member has an independent health profile. Relatives' conditions become family history for blood relatives."
        action={<div className="flex gap-2">
          <Button variant="secondary" onClick={() => setAddRelative(true)}><UserPlus className="h-4 w-4" /> Add relative</Button>
          <Button onClick={() => setAddMember(true)}><Plus className="h-4 w-4" /> Add member</Button>
        </div>} />
      <ErrorNote error={members.error || tree.error || act.error} />

      <div className="mb-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {members.data?.map((m) => (
          <Link key={m.id} href={`/members/${m.id}`}>
            <Card className="h-full transition hover:border-teal">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-navy">{m.full_name}</div>
                {m.is_synthetic && <Badge tone="amber">Synthetic</Badge>}
              </div>
              <div className="text-sm text-muted">{m.relationship_label} · {m.age ?? "?"} yrs · {m.gender ?? "—"}</div>
              <div className="mt-3 flex flex-wrap gap-1">
                {m.conditions.map((c) => <Badge key={c.id} tone="navy">{c.name}</Badge>)}
                {m.allergies.map((a, i) => <Badge key={i} tone={a.severity === "severe" ? "red" : "amber"}>Allergy: {a.allergen}</Badge>)}
              </div>
            </Card>
          </Link>
        ))}
        {!members.data?.length && <Empty>No members yet. Add yourself and your family members.</Empty>}
      </div>

      <Card>
        <CardTitle action={<Button size="sm" variant="secondary" onClick={() => setAddEdge(true)}>Link people</Button>}>
          <span className="inline-flex items-center gap-2"><Users className="h-4 w-4" /> Family tree</span>
        </CardTitle>
        {!people.length ? <Empty>Add members and relatives, then link them as parent/child or spouses.</Empty> : (
          <div className="space-y-5">
            {rows.map((row, i) => (
              <div key={i}>
                <div className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Generation {i + 1}</div>
                <div className="flex flex-wrap gap-3">
                  {row.map((p) => {
                    const parentsOf = tree.data!.edges.filter((e) => e.kind === "parent" && e.from === p.key);
                    const spouse = tree.data!.edges.filter((e) => e.kind === "spouse" && (e.from === p.key || e.to === p.key));
                    return (
                      <div key={p.key} className={`w-60 rounded-md border p-3 text-sm ${p.is_member ? "border-teal bg-teal-soft/40" : "border-line bg-white"}`}>
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-navy">{p.name}</span>
                          {p.is_member ? <Badge tone="teal">Member</Badge> : <Badge>{p.is_living ? "Relative" : "Relative (deceased)"}</Badge>}
                        </div>
                        {spouse.map((e) => <div key={e.id} className="mt-1 text-xs text-muted">Spouse of {nameOf(e.from === p.key ? e.to : e.from)}</div>)}
                        {parentsOf.length > 0 && <div className="mt-1 text-xs text-muted">Parent of {parentsOf.map((e) => nameOf(e.to)).join(", ")}</div>}
                        <div className="mt-2 flex flex-wrap gap-1">
                          {p.conditions.map((c, j) => <Badge key={j} tone="navy">{c}</Badge>)}
                        </div>
                        <div className="mt-2 flex gap-3">
                          <button className="text-xs text-teal" onClick={() => setCondFor(p.key)}>+ Condition</button>
                          {!p.is_member && (
                            <button className="text-xs text-red-700" onClick={() => act.run(async () => {
                              if (!confirm(`Remove ${p.name} and their recorded conditions from the tree?`)) return;
                              await api(`/api/relatives/${p.key.slice(2)}`, { method: "DELETE" });
                              await reloadAll();
                            })}><Trash2 className="inline h-3 w-3" /> Remove</button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
            <details className="text-sm">
              <summary className="cursor-pointer text-muted">Links ({tree.data?.edges.length})</summary>
              <ul className="mt-2 space-y-1">
                {tree.data?.edges.map((e) => (
                  <li key={e.id} className="flex items-center gap-2">
                    <span>{nameOf(e.from)} {e.kind === "parent" ? "→ parent of →" : "↔ spouse ↔"} {nameOf(e.to)}</span>
                    <button className="text-xs text-red-700" onClick={() => act.run(async () => { await api(`/api/relationships/${e.id}`, { method: "DELETE" }); await tree.reload(); })}>remove</button>
                  </li>
                ))}
              </ul>
            </details>
          </div>
        )}
      </Card>

      <AddMemberModal open={addMember} onClose={() => setAddMember(false)} onSaved={reloadAll} />
      <AddRelativeModal open={addRelative} onClose={() => setAddRelative(false)} onSaved={reloadAll} />
      <AddEdgeModal open={addEdge} onClose={() => setAddEdge(false)} people={people} onSaved={tree.reload} />
      <AddConditionModal personKey={condFor} name={condFor ? nameOf(condFor) : ""} onClose={() => setCondFor(null)} onSaved={reloadAll} />
    </div>
  );
}

function AddMemberModal({ open, onClose, onSaved }: { open: boolean; onClose: () => void; onSaved: () => void }) {
  const empty = { full_name: "", relationship_label: "", date_of_birth: "", gender: "", blood_group: "", height_cm: "", weight_kg: "",
    emergency_contact: "", diet_type: "non_vegetarian", guardian_consent: false };
  const [f, setF] = useState(empty);
  const { busy, error, run } = useAction();
  const [now] = useState(() => Date.now());
  const isChild = f.date_of_birth && (now - new Date(f.date_of_birth).getTime()) / 3.156e10 < 18;
  return (
    <Modal open={open} onClose={onClose} title="Add family member">
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api("/api/members", { method: "POST", json: { ...f, date_of_birth: f.date_of_birth || null, gender: f.gender || null,
          blood_group: f.blood_group || null, height_cm: f.height_cm ? Number(f.height_cm) : null, weight_kg: f.weight_kg ? Number(f.weight_kg) : null,
          measured_on: f.height_cm || f.weight_kg ? new Date().toISOString().slice(0, 10) : null, emergency_contact: f.emergency_contact || null } });
        setF(empty); onSaved(); onClose();
      }); }}>
        <Field label="Full name" className="col-span-2"><Input required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
        <Field label="Relationship"><Select required value={f.relationship_label} onChange={(e) => setF({ ...f, relationship_label: e.target.value })}>
          <option value="">Select…</option>{["self", "father", "mother", "spouse", "son", "daughter", "sibling", "grandparent", "other"].map((r) => <option key={r}>{r}</option>)}
        </Select></Field>
        <Field label="Date of birth"><Input type="date" value={f.date_of_birth} onChange={(e) => setF({ ...f, date_of_birth: e.target.value })} /></Field>
        <Field label="Gender"><Select value={f.gender} onChange={(e) => setF({ ...f, gender: e.target.value })}><option value="">—</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option></Select></Field>
        <Field label="Blood group"><Select value={f.blood_group} onChange={(e) => setF({ ...f, blood_group: e.target.value })}><option value="">—</option>{["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((b) => <option key={b}>{b}</option>)}</Select></Field>
        <Field label="Height (cm)"><Input type="number" value={f.height_cm} onChange={(e) => setF({ ...f, height_cm: e.target.value })} /></Field>
        <Field label="Weight (kg)"><Input type="number" value={f.weight_kg} onChange={(e) => setF({ ...f, weight_kg: e.target.value })} /></Field>
        <Field label="Diet"><Select value={f.diet_type} onChange={(e) => setF({ ...f, diet_type: e.target.value })}><option value="non_vegetarian">Non-vegetarian</option><option value="eggetarian">Vegetarian + eggs</option><option value="vegetarian">Vegetarian</option></Select></Field>
        <Field label="Emergency contact"><Input value={f.emergency_contact} onChange={(e) => setF({ ...f, emergency_contact: e.target.value })} /></Field>
        {isChild && (
          <label className="col-span-2 flex items-start gap-2 rounded-md bg-amber-soft p-3 text-sm">
            <input type="checkbox" checked={f.guardian_consent} onChange={(e) => setF({ ...f, guardian_consent: e.target.checked })} className="mt-1" />
            I am this child&apos;s parent or legal guardian and consent to keeping their health records here.
          </label>
        )}
        <div className="col-span-2"><ErrorNote error={error} /></div>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save member</Button></div>
      </form>
    </Modal>
  );
}

function AddRelativeModal({ open, onClose, onSaved }: { open: boolean; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ full_name: "", gender: "", is_living: true, birth_year: "" });
  const { busy, error, run } = useAction();
  return (
    <Modal open={open} onClose={onClose} title="Add a relative (no app profile)">
      <p className="mb-3 text-sm text-muted">For grandparents or other relatives whose conditions matter for family history. Then link them on the tree.</p>
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api("/api/relatives", { method: "POST", json: { ...f, gender: f.gender || null, birth_year: f.birth_year ? Number(f.birth_year) : null } });
        setF({ full_name: "", gender: "", is_living: true, birth_year: "" }); onSaved(); onClose();
      }); }}>
        <Field label="Name" className="col-span-2"><Input required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
        <Field label="Gender"><Select value={f.gender} onChange={(e) => setF({ ...f, gender: e.target.value })}><option value="">—</option><option value="female">Female</option><option value="male">Male</option></Select></Field>
        <Field label="Birth year"><Input type="number" value={f.birth_year} onChange={(e) => setF({ ...f, birth_year: e.target.value })} /></Field>
        <label className="col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={!f.is_living} onChange={(e) => setF({ ...f, is_living: !e.target.checked })} /> Deceased</label>
        <div className="col-span-2"><ErrorNote error={error} /></div>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Add relative</Button></div>
      </form>
    </Modal>
  );
}

function AddEdgeModal({ open, onClose, people, onSaved }: { open: boolean; onClose: () => void; people: Tree["people"]; onSaved: () => void }) {
  const [f, setF] = useState({ from_key: "", kind: "parent", to_key: "" });
  const { busy, error, run } = useAction();
  return (
    <Modal open={open} onClose={onClose} title="Link two people">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => { await api("/api/relationships", { method: "POST", json: f }); onSaved(); onClose(); }); }}>
        <Field label="Person"><Select required value={f.from_key} onChange={(e) => setF({ ...f, from_key: e.target.value })}><option value="">Select…</option>{people.map((p) => <option key={p.key} value={p.key}>{p.name}</option>)}</Select></Field>
        <Field label="is the"><Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="parent">parent of</option><option value="spouse">spouse of</option></Select></Field>
        <Field label="Person"><Select required value={f.to_key} onChange={(e) => setF({ ...f, to_key: e.target.value })}><option value="">Select…</option>{people.map((p) => <option key={p.key} value={p.key}>{p.name}</option>)}</Select></Field>
        <ErrorNote error={error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save link</Button></div>
      </form>
    </Modal>
  );
}

