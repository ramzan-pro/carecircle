"use client";
import { AlertTriangle, Ban, Info, Stethoscope } from "lucide-react";
import type { FoodsByGroup, MedGuidance, Recommendation } from "@/lib/types";
import { Badge, Card } from "./ui";

export const GROUP_LABELS: Record<string, string> = {
  fruits: "Fruits", vegetables: "Vegetables", nuts_seeds: "Nuts / seeds", animal: "Meat / fish / eggs / dairy",
  grains_legumes: "Grains / legumes / other",
};

export function FoodsGrid({ foods }: { foods?: FoodsByGroup }) {
  const groups = Object.entries(foods ?? {}).filter(([, v]) => v.length);
  if (!groups.length) return null;
  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {groups.map(([g, items]) => (
        <div key={g} className="rounded-md border border-line bg-white p-2.5">
          <div className="mb-1 text-xs font-semibold text-teal">{GROUP_LABELS[g] ?? g}</div>
          <ul className="space-y-0.5 text-sm">
            {items.map((f) => (
              <li key={f.food}>
                {f.food} <span className="text-xs text-muted">({f.nutrients.join(", ")})</span>
                {f.note && <div className="text-xs text-amber-800">{f.note}</div>}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

export function GuidanceCard({ g }: { g: MedGuidance }) {
  if (g.status === "no_reference")
    return (
      <Card className="border-dashed">
        <div className="flex items-start gap-2 text-sm">
          <Info className="mt-0.5 h-4 w-4 text-muted" />
          <div><b className="text-navy">{g.medicine}</b>{g.generic ? ` (${g.generic})` : ""} — {g.message}</div>
        </div>
      </Card>
    );
  return (
    <Card>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <b className="text-navy">{g.medicine}</b>
        {g.generic && <span className="text-sm text-muted">({g.generic})</span>}
        <Badge tone="slate">{g.label}</Badge>
        {g.nutrients?.map((n) => <Badge key={n} tone="teal">{n}</Badge>)}
        {g.clinician_review && <Badge tone="amber"><Stethoscope className="mr-1 h-3 w-3" />Clinician review</Badge>}
      </div>
      <p className="text-sm"><b>Why:</b> {g.effect}</p>
      {g.status === "needs_doctor" ? (
        <p className="mt-2 flex items-start gap-2 rounded-md bg-amber-soft p-2 text-sm text-amber-900"><AlertTriangle className="mt-0.5 h-4 w-4" />{g.message}</p>
      ) : (
        <p className="mt-1 text-sm"><b>Guidance:</b> {g.guidance}</p>
      )}
      {!!g.foods_avoid?.length && (
        <p className="mt-2 flex items-start gap-2 text-sm text-red-800"><Ban className="mt-0.5 h-4 w-4" />Avoid / separate: {g.foods_avoid.join("; ")}</p>
      )}
      {g.status === "guidance" && <div className="mt-3"><FoodsGrid foods={g.foods} /></div>}
      {g.visit_question && <p className="mt-2 text-sm text-muted">Question for your doctor: “{g.visit_question}”</p>}
      <p className="mt-2 text-xs text-muted">Source: {g.source}. Food suggestions are not treatment and do not replace prescribed care.</p>
    </Card>
  );
}

export function RecommendationCard({ r, onDismiss }: { r: Recommendation; onDismiss?: () => void }) {
  const c = r.content;
  return (
    <Card className={r.status === "blocked" ? "border-red-200" : ""}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <b className="text-navy">{r.title}</b>
        <Badge tone="slate">{r.trigger === "lab_result" ? "From a test result" : r.trigger === "medication" ? "From a medicine" : "Manual"}</Badge>
        {r.clinician_review && <Badge tone="amber">Clinician review suggested</Badge>}
        {r.status === "blocked" && <Badge tone="red">Held back by safety check</Badge>}
        {onDismiss && <button onClick={onDismiss} className="ml-auto text-xs text-muted hover:text-navy">Dismiss</button>}
      </div>
      {r.status === "blocked" ? (
        <p className="text-sm text-red-800">The Preventive Care Agent stopped this suggestion: {r.validation?.issues.map((i) => i.problem).join("; ")}</p>
      ) : (
        <>
          {c.reason && <p className="text-sm text-muted">{c.reason}</p>}
          {c.effect && <p className="text-sm"><b>Why:</b> {c.effect}</p>}
          {c.message && <p className="mt-1 rounded-md bg-amber-soft p-2 text-sm text-amber-900">{c.message}</p>}
          {c.summary && <p className="mt-2 text-sm">{c.summary}</p>}
          {c.guidance && !c.summary && <p className="mt-1 text-sm">{c.guidance}</p>}
          {!!c.meal_ideas?.length && (
            <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm">{c.meal_ideas.map((m, i) => <li key={i}>{m}</li>)}</ul>
          )}
          {!!c.foods_avoid?.length && <p className="mt-2 text-sm text-red-800">Avoid / separate: {c.foods_avoid.join("; ")}</p>}
          {c.foods && <div className="mt-3"><FoodsGrid foods={c.foods} /></div>}
          {c.source && <p className="mt-2 text-xs text-muted">Source: {c.source}</p>}
        </>
      )}
    </Card>
  );
}
