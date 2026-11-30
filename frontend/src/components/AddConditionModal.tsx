"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useApi";
import { Button, ErrorNote, Field, Input, Modal, Select } from "./ui";

export function AddConditionModal({ personKey, name, onClose, onSaved }: { personKey: string | null; name: string; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ name: "", onset_age: "", source: "user_reported" });
  const { busy, error, run } = useAction();
  return (
    <Modal open={!!personKey} onClose={onClose} title={`Add a condition for ${name}`}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api("/api/conditions", { method: "POST", json: { person_key: personKey, name: f.name, onset_age: f.onset_age ? Number(f.onset_age) : null, source: f.source } });
        setF({ name: "", onset_age: "", source: "user_reported" }); onSaved(); onClose();
      }); }}>
        <Field label="Condition" hint="e.g. Type 2 diabetes, hypertension, heart disease, thyroid disease, cancer"><Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Approximate age when it started (optional)"><Input type="number" value={f.onset_age} onChange={(e) => setF({ ...f, onset_age: e.target.value })} /></Field>
        <Field label="Source"><Select value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>
          <option value="user_reported">Reported by family (not documented)</option><option value="doctor_documented">Documented by a doctor</option>
        </Select></Field>
        <ErrorNote error={error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy}>Save</Button></div>
      </form>
    </Modal>
  );
}
