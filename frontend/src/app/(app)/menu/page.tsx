"use client";
import { useState } from "react";
import { Check, Download, RefreshCw, ShoppingBasket } from "lucide-react";
import { api, download, fmtDate } from "@/lib/api";
import { runJob } from "@/lib/jobs";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, cn, Empty, ErrorNote, Input, Modal, PageHeader, Spinner } from "@/components/ui";

type Item = { id: number; day_index: number; meal: string; dish: string; ingredients: string[]; cooked: boolean };
type Plan = {
  id: number; week_start: string; created_at: string; items: Item[];
  content: {
    days: string[]; adjustments: { member: string; age_group: string; notes: string[] }[];
    grocery_list: { item: string; times_used: number; group: string }[];
    daily_coverage: { day: string; nutrients: string[]; food_groups: string[] }[];
    replaced: { day: string; meal: string; removed: string; because: string[]; replacement: string | null }[];
    constraints: { diet_type_for_shared_menu: string; exclude_allergens: string[]; exclude_foods: string[]; cuisine: string };
  };
};
const MEALS = ["breakfast", "lunch", "dinner", "snack"];

export default function MenuPage() {
  const plan = useApi<Plan | null>("/api/menus/current");
  const gen = useAction();
  const [swap, setSwap] = useState<Item | null>(null);
  const p = plan.data;

  return (
    <div>
      <PageHeader title="Weekly family menu" subtitle="One home-cooked menu everyone in the household can eat, with notes for each member."
        action={<div className="flex gap-2">
          {p && <Button variant="secondary" onClick={() => gen.run(() => download(`/api/menus/${p.id}/pdf`, `family-menu-${p.week_start}.pdf`))}><Download className="h-4 w-4" /> PDF</Button>}
          <Button loading={gen.busy} onClick={() => gen.run(async () => { await runJob("/api/menus/generate"); await plan.reload(); })}>
            <RefreshCw className="h-4 w-4" /> {p ? "Make a new menu" : "Create this week's menu"}</Button>
        </div>} />
      <ErrorNote error={plan.error || gen.error} />
      {gen.busy && <p className="mb-3 text-sm text-muted">The Nutrition Agent is checking every member&apos;s age, allergies, diet and medicines…</p>}
      {plan.loading && !p ? <Spinner /> : !p ? <Empty>No menu yet for this week.</Empty> : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted">Week of <b className="text-navy">{fmtDate(p.week_start)}</b> · {p.content.constraints.cuisine}</span>
            <Badge tone="teal">Shared diet: {p.content.constraints.diet_type_for_shared_menu.replace("_", "-")}</Badge>
            {p.content.constraints.exclude_allergens.map((a) => <Badge key={a} tone="red">No {a} (severe allergy)</Badge>)}
            {p.content.constraints.exclude_foods.map((a) => <Badge key={a} tone="amber">No {a} (medicine)</Badge>)}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-separate border-spacing-1 text-sm">
              <thead><tr><th className="w-28" />{MEALS.map((m) => <th key={m} className="rounded-md bg-navy p-2 text-left capitalize text-white">{m}</th>)}</tr></thead>
              <tbody>{p.content.days.map((day, di) => (
                <tr key={day}>
                  <td className="align-top"><div className="font-semibold text-navy">{day}</div>
                    <div className="mt-1 text-[11px] leading-tight text-muted">{p.content.daily_coverage[di]?.food_groups.length ?? 0}/5 food groups</div></td>
                  {MEALS.map((meal) => {
                    const it = p.items.find((i) => i.day_index === di && i.meal === meal);
                    return (
                      <td key={meal} className={cn("rounded-md border border-line bg-white p-2 align-top", it?.cooked && "bg-teal-soft/50")}>
                        {it ? <>
                          <div className="font-medium">{it.dish}</div>
                          <div className="mt-0.5 text-xs text-muted">{it.ingredients.join(", ")}</div>
                          <div className="mt-1 flex gap-2 text-xs">
                            <button className={it.cooked ? "text-teal" : "text-muted hover:text-teal"} onClick={() => gen.run(async () => { await api(`/api/menu-items/${it.id}`, { method: "PATCH", json: { cooked: !it.cooked } }); plan.reload(); })}>
                              <Check className="inline h-3 w-3" /> {it.cooked ? "Cooked" : "Mark cooked"}</button>
                            <button className="text-muted hover:text-teal" onClick={() => setSwap(it)}>Swap</button>
                          </div>
                        </> : "—"}
                      </td>
                    );
                  })}
                </tr>
              ))}</tbody>
            </table>
          </div>
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            <Card>
              <CardTitle>Notes for each member</CardTitle>
              {!p.content.adjustments.length ? <Empty>No special notes.</Empty> : (
                <ul className="space-y-3 text-sm">{p.content.adjustments.map((a) => (
                  <li key={a.member}><b className="text-navy">{a.member}</b> <Badge>{a.age_group.replace("_", " ")}</Badge>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5">{a.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></li>
                ))}</ul>
              )}
              {!!p.content.replaced.length && <p className="mt-3 text-xs text-muted">The allergen check replaced {p.content.replaced.length} dish(es) before sharing.</p>}
            </Card>
            <Card>
              <CardTitle><span className="inline-flex items-center gap-2"><ShoppingBasket className="h-4 w-4" /> Grocery list</span></CardTitle>
              {Object.entries(p.content.grocery_list.reduce<Record<string, string[]>>((acc, g) => { (acc[g.group] ??= []).push(`${g.item}${g.times_used > 1 ? ` ×${g.times_used}` : ""}`); return acc; }, {}))
                .map(([group, items]) => (
                  <div key={group} className="mb-2 text-sm"><div className="text-xs font-semibold text-teal">{group}</div>{items.join(", ")}</div>
                ))}
            </Card>
          </div>
          <p className="mt-4 text-xs text-muted">General healthy-eating guidance for the family, not a medical diet. Members with conditions that need a specific diet should check with their doctor or a dietitian.</p>
        </>
      )}
      <SwapModal item={swap} onClose={() => setSwap(null)} onSaved={plan.reload} />
    </div>
  );
}

function SwapModal({ item, onClose, onSaved }: { item: Item | null; onClose: () => void; onSaved: () => void }) {
  const [dish, setDish] = useState("");
  const [ing, setIng] = useState("");
  const { busy, error, run } = useAction();
  return (
    <Modal open={!!item} onClose={onClose} title={`Swap: ${item?.dish ?? ""}`}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api(`/api/menu-items/${item!.id}`, { method: "PATCH", json: { dish, ingredients: ing.split(",").map((s) => s.trim()).filter(Boolean) } });
        setDish(""); setIng(""); onSaved(); onClose();
      }); }}>
        <Input required placeholder="New dish" value={dish} onChange={(e) => setDish(e.target.value)} />
        <Input placeholder="Main ingredients, comma separated" value={ing} onChange={(e) => setIng(e.target.value)} />
        <p className="text-xs text-muted">Remember the allergies in your family when choosing a swap.</p>
        <ErrorNote error={error} />
        <div className="flex justify-end"><Button loading={busy}>Save swap</Button></div>
      </form>
    </Modal>
  );
}
