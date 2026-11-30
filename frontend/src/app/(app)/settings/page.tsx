"use client";
import { useState } from "react";
import { api, fmtDate } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Family } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, ErrorNote, Field, Input, PageHeader, Select } from "@/components/ui";

type Config = {
  ai_provider: string; ai_gateway_configured: boolean; llm_enabled: boolean; models: Record<string, string>; fallback_model: string;
  storage_provider: string; weather_provider: string; notification_provider: string; features: Record<string, boolean>;
  visit_brief_lead_hours: number;
};
type Audit = { id: number; action: string; entity: string; entity_id: string | null; created_at: string };

export default function SettingsPage() {
  const { refresh } = useAuth();
  const fam = useApi<Family>("/api/family");
  const cfg = useApi<Config>("/api/system/config");
  const audit = useApi<Audit[]>("/api/audit-logs");
  const [edits, setF] = useState<Partial<Family>>({});
  const f: Partial<Family> = { ...(fam.data ?? {}), ...edits }; // saved values with the user's unsaved changes on top
  const save = useAction();
  const ping = useAction();
  const [pingResult, setPing] = useState<Record<string, unknown> | null>(null);

  return (
    <div>
      <PageHeader title="Settings" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Family settings</CardTitle>
          <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); save.run(async () => {
            await api("/api/family", { method: "PATCH", json: { ...f, latitude: f.latitude === null || f.latitude === undefined || String(f.latitude) === "" ? null : Number(f.latitude),
              longitude: f.longitude === null || f.longitude === undefined || String(f.longitude) === "" ? null : Number(f.longitude) } });
            await fam.reload(); setF({}); await refresh();
          }); }}>
            <Field label="Family name" className="col-span-2"><Input value={f.name ?? ""} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Cuisine for the weekly menu" className="col-span-2"><Input value={f.cuisine ?? ""} onChange={(e) => setF({ ...f, cuisine: e.target.value })} /></Field>
            <Field label="Weekly grocery budget"><Input value={f.weekly_budget ?? ""} onChange={(e) => setF({ ...f, weekly_budget: e.target.value })} placeholder="e.g. PKR 15,000" /></Field>
            <Field label="Weekly menu day"><Select value={f.menu_day ?? "sunday"} onChange={(e) => setF({ ...f, menu_day: e.target.value })}>
              {["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].map((d) => <option key={d} value={d}>{d}</option>)}</Select></Field>
            <Field label="City (for weather)"><Input value={f.location_name ?? ""} onChange={(e) => setF({ ...f, location_name: e.target.value })} /></Field>
            <Field label="Notification email"><Input type="email" value={f.notification_email ?? ""} onChange={(e) => setF({ ...f, notification_email: e.target.value })} /></Field>
            <Field label="Latitude"><Input value={f.latitude ?? ""} onChange={(e) => setF({ ...f, latitude: e.target.value as unknown as number })} /></Field>
            <Field label="Longitude"><Input value={f.longitude ?? ""} onChange={(e) => setF({ ...f, longitude: e.target.value as unknown as number })} /></Field>
            <div className="col-span-2"><ErrorNote error={save.error} /></div>
            <div className="col-span-2 flex justify-end"><Button loading={save.busy}>Save</Button></div>
          </form>
        </Card>
        <Card>
          <CardTitle action={<Button size="sm" variant="secondary" loading={ping.busy} onClick={() => ping.run(async () => setPing(await api("/api/system/llm")))}>Test connection</Button>}>AI model configuration</CardTitle>
          {cfg.data && (
            <div className="space-y-2 text-sm">
              <div>Provider: <b>{cfg.data.ai_provider}</b> {cfg.data.llm_enabled ? <Badge tone="teal">Key configured</Badge> : <Badge tone="amber">No key — offline mock mode</Badge>}</div>
              <div className="text-muted">Gateway: {cfg.data.ai_gateway_configured ? "configured (address kept private)" : "not configured"}</div>
              <table className="w-full"><tbody>{Object.entries(cfg.data.models).map(([a, m]) => (
                <tr key={a} className="border-t border-line"><td className="py-1 capitalize">{a.replace("_", " ")} agent</td><td className="font-mono text-xs">{m}</td></tr>
              ))}<tr className="border-t border-line"><td className="py-1">Fallback</td><td className="font-mono text-xs">{cfg.data.fallback_model}</td></tr></tbody></table>
              <div className="flex flex-wrap gap-1">{Object.entries(cfg.data.features).map(([k, v]) => <Badge key={k} tone={v ? "teal" : "slate"}>{k.replace("_", " ")}: {v ? "on" : "off"}</Badge>)}</div>
              <p className="text-xs text-muted">Models, gateway and key are set in <code>backend/.env</code> (AI_MODEL_MAIN, AI_MODEL_FAST, AI_MODEL_&lt;AGENT&gt;). The key is never sent to the browser.</p>
              {pingResult && <pre className="overflow-x-auto rounded bg-slate-50 p-2 text-xs">{JSON.stringify(pingResult, null, 2)}</pre>}
              <ErrorNote error={ping.error} />
            </div>
          )}
        </Card>
        <Card className="lg:col-span-2">
          <CardTitle>Audit log</CardTitle>
          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-sm"><tbody>{audit.data?.map((a) => (
              <tr key={a.id} className="border-t border-line"><td className="py-1.5 text-muted">{fmtDate(a.created_at, true)}</td><td>{a.action}</td><td>{a.entity}{a.entity_id ? ` #${a.entity_id}` : ""}</td></tr>
            ))}</tbody></table>
          </div>
        </Card>
      </div>
    </div>
  );
}
