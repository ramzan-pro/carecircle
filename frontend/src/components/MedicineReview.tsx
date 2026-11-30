"use client";
import { CheckCircle2, HelpCircle, Languages, Trash2 } from "lucide-react";
import type { ExtractedMedicine } from "@/lib/types";
import { Badge, cn, Field, Input } from "./ui";

/** One medicine on the document review screen: name readings, brand match, Urdu instructions + translation. */
export function MedicineReview({ m, index, disabled, onChange, onRemove }: {
  m: ExtractedMedicine; index: number; disabled: boolean; onChange: (m: ExtractedMedicine) => void; onRemove: () => void;
}) {
  const set = (patch: Partial<ExtractedMedicine>) => onChange({ ...m, ...patch });
  const uncertain = m.name_check === "uncertain" || (m.confidence !== undefined && m.confidence < 0.5 && !m.name_check);
  const instrUnsure = m.instruction_readings_agree === false;
  const ref = m.reference_match;
  const usingSuggestion = ref && m.name_as_written.toLowerCase().includes(ref.brand.toLowerCase());

  return (
    <div className={cn("mb-3 rounded-md border p-3", uncertain || instrUnsure ? "border-amber-300 bg-amber-soft/40" : "border-line")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-navy text-xs text-white">{index + 1}</span>
        {m.name_agreement && (
          <Badge tone={m.name_check === "uncertain" ? "amber" : "teal"}>
            {m.name_check === "uncertain" ? <HelpCircle className="mr-1 h-3 w-3" /> : <CheckCircle2 className="mr-1 h-3 w-3" />}
            Name read {m.name_readings?.length ?? 1}×: {m.name_agreement} agree
          </Badge>
        )}
        {ref && <Badge tone="navy">Known brand: {ref.brand} → {ref.generic}</Badge>}
        {!ref && m.name_check && <Badge tone="amber">Not in medicine list</Badge>}
        {!disabled && <button type="button" className="ml-auto text-muted hover:text-red-700" aria-label="Remove medicine" onClick={onRemove}><Trash2 className="h-4 w-4" /></button>}
      </div>

      <div className="grid gap-2 md:grid-cols-12">
        <Field label="Name as written" className="md:col-span-5">
          <Input disabled={disabled} value={m.name_as_written} onChange={(e) => set({ name_as_written: e.target.value })} />
        </Field>
        <Field label="Strength" className="md:col-span-2">
          <Input disabled={disabled} value={m.strength ?? ""} onChange={(e) => set({ strength: e.target.value })} />
        </Field>
        <Field label="Generic (active ingredients)" className="md:col-span-5">
          <Input disabled={disabled} value={m.generic_name ?? ""} placeholder="e.g. metformin" onChange={(e) => set({ generic_name: e.target.value || null })} />
        </Field>
      </div>

      {!disabled && ref && !usingSuggestion && (
        <button type="button" className="mt-1 text-xs text-teal"
          onClick={() => set({ name_as_written: `Tab. ${ref.brand}`, generic_name: ref.generic, drug_class: ref.drug_class })}>
          Use “{ref.brand}” from the medicine list
        </button>
      )}
      {!!m.other_possible_readings?.length && (
        <div className="mt-1 flex flex-wrap items-center gap-1 text-xs text-muted">
          Other possible readings:
          {m.other_possible_readings.map((r) => (
            <button key={r} type="button" disabled={disabled} onClick={() => set({ name_as_written: r })}
              className="rounded border border-line bg-white px-1.5 py-0.5 hover:border-teal disabled:cursor-default">{r}</button>
          ))}
        </div>
      )}

      <div className="mt-3 grid gap-2 md:grid-cols-2">
        <Field label="Instructions as written (Urdu / original)">
          <Input disabled={disabled} className="urdu h-12 text-base" dir="rtl" value={m.instructions_original ?? m.dosage_instructions ?? ""}
            onChange={(e) => set({ instructions_original: e.target.value, dosage_instructions: e.target.value })} />
        </Field>
        <Field label="English translation (please check)">
          <Input disabled={disabled} className="h-12" value={m.instructions_english ?? ""} onChange={(e) => set({ instructions_english: e.target.value })} />
        </Field>
        <Field label="Duration">
          <Input disabled={disabled} value={m.duration ?? ""} placeholder="e.g. 1 month" onChange={(e) => set({ duration: e.target.value })} />
        </Field>
        {m.instruction_agreement && (
          <div className="flex items-end pb-2 text-xs">
            <Badge tone={instrUnsure ? "amber" : "teal"}><Languages className="mr-1 h-3 w-3" />Instructions read {m.instruction_readings?.length ?? 1}×: {m.instruction_agreement} agree</Badge>
          </div>
        )}
      </div>
      {!!m.instruction_readings && m.instruction_readings.length > 1 && (
        <details className="mt-2 text-xs">
          <summary className="cursor-pointer text-muted">See each reading of the instructions</summary>
          <ul className="mt-1 space-y-1">
            {m.instruction_readings.map((r, i) => (
              <li key={i} className="rounded bg-white p-1.5">
                {r.urdu && <div className="urdu text-sm">{r.urdu}</div>}
                <div>{r.english}{r.duration ? ` · ${r.duration}` : ""}</div>
                {!disabled && <button type="button" className="text-teal" onClick={() => set({ instructions_original: r.urdu, dosage_instructions: r.urdu, instructions_english: r.english, duration: r.duration })}>Use this reading</button>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
