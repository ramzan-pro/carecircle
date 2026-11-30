"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import type { MedGuidance, Member, Recommendation } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Card, CardTitle, cn, Empty, ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { GROUP_LABELS, GuidanceCard, RecommendationCard } from "@/components/Nutrition";

type Ref = { nutrients: Record<string, string>; groups: Record<string, string>; table: Record<string, Record<string, string[]>> };

export default function NutritionPage() {
  const members = useApi<Member[]>("/api/members");
  const [picked, setMid] = useState<number | null>(null);
  const mid = picked ?? members.data?.[0]?.id ?? null; // first member until one is chosen
  const recs = useApi<Recommendation[]>(mid ? `/api/recommendations?member_id=${mid}` : null);
  const guidance = useApi<MedGuidance[]>(mid ? `/api/members/${mid}/medicine-guidance` : null);
  const ref = useApi<Ref>("/api/reference/foods");
  const act = useAction();
  const [showRef, setShowRef] = useState(false);

  return (
    <div>
      <PageHeader title="Nutrition" subtitle="Food suggestions from verified results and prescribed medicines. Nutrient facts come from a structured food database, not from the AI." />
      <div className="mb-5 flex flex-wrap gap-2">
        {members.data?.map((m) => (
          <button key={m.id} onClick={() => setMid(m.id)}
            className={cn("rounded-full border px-3 py-1 text-sm", mid === m.id ? "border-teal bg-teal text-white" : "border-line bg-white hover:border-teal")}>{m.full_name}</button>
        ))}
      </div>
      <ErrorNote error={recs.error || guidance.error || act.error} />
      <div className="grid gap-6 lg:grid-cols-2">
        <section>
          <h2 className="mb-2 font-semibold text-navy">Food suggestions</h2>
          {recs.loading ? <Spinner /> : !recs.data?.length ? <Empty>No suggestions yet. They are created when a test result or prescription is verified.</Empty> : (
            <div className="space-y-3">{recs.data.map((r) => <RecommendationCard key={r.id} r={r} onDismiss={() => act.run(async () => { await api(`/api/recommendations/${r.id}/dismiss`, { method: "POST" }); recs.reload(); })} />)}</div>
          )}
        </section>
        <section>
          <h2 className="mb-2 font-semibold text-navy">Based on current medicines</h2>
          {guidance.loading ? <Spinner /> : !guidance.data?.length ? <Empty>No active medicines.</Empty> : (
            <div className="space-y-3">{guidance.data.map((g, i) => <GuidanceCard key={i} g={g} />)}</div>
          )}
        </section>
      </div>
      <Card className="mt-8">
        <CardTitle action={<button className="text-sm text-teal" onClick={() => setShowRef(!showRef)}>{showRef ? "Hide" : "Show"}</button>}>Nutrient and food reference</CardTitle>
        {showRef && ref.data && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead><tr className="bg-navy text-left text-white"><th className="p-2">Nutrient</th>{Object.keys(ref.data.groups).map((g) => <th key={g} className="p-2">{GROUP_LABELS[g]}</th>)}</tr></thead>
              <tbody>{Object.entries(ref.data.nutrients).map(([n, label], i) => (
                <tr key={n} className={i % 2 ? "bg-slate-50" : ""}><td className="p-2 font-medium">{label}</td>
                  {Object.keys(ref.data!.groups).map((g) => <td key={g} className="p-2 align-top">{ref.data!.table[n][g].join(", ") || "—"}</td>)}</tr>
              ))}</tbody>
            </table>
            <p className="mt-2 text-xs text-muted">Sources: USDA FoodData Central; NIH Office of Dietary Supplements fact sheets. Organic preference is an optional filter; organic food is not assumed to contain more vitamins.</p>
          </div>
        )}
      </Card>
    </div>
  );
}
