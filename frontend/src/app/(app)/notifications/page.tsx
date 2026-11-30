"use client";
import Link from "next/link";
import { api, fmtDate } from "@/lib/api";
import type { Notification } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, cn, Empty, ErrorNote, PageHeader, Spinner } from "@/components/ui";

type Pref = { category: string; label: string; enabled: boolean; in_app: boolean; email: boolean };

export default function NotificationsPage() {
  const n = useApi<Notification[]>("/api/notifications");
  const prefs = useApi<Pref[]>("/api/notification-preferences");
  const act = useAction();

  const savePref = (p: Pref, patch: Partial<Pref>) => act.run(async () => {
    await api("/api/notification-preferences", { method: "PUT", json: [{ ...p, ...patch }] });
    prefs.reload();
  });

  return (
    <div>
      <PageHeader title="Notifications" subtitle="Reminders and updates prepared by the agents. Every message passes a safety check before it is delivered."
        action={<Button variant="secondary" onClick={() => act.run(async () => { await api("/api/notifications/read-all", { method: "POST" }); n.reload(); })}>Mark all read</Button>} />
      <ErrorNote error={n.error || act.error} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2 lg:col-span-2">
          {n.loading && !n.data ? <Spinner /> : !n.data?.length ? <Empty>No notifications yet. Run today&apos;s agents from the dashboard.</Empty> :
            n.data.map((x) => (
              <Card key={x.id} className={cn("p-4", !x.read && "border-teal")} onClick={() => !x.read && api(`/api/notifications/${x.id}/read`, { method: "POST" }).then(n.reload)}>
                <div className="flex flex-wrap items-center gap-2">
                  <b className="text-navy">{x.title}</b>
                  <Badge>{x.category.replace("_", " ")}</Badge>
                  {x.status === "blocked" && <Badge tone="red">Blocked by safety check</Badge>}
                  {!x.read && <Badge tone="teal">New</Badge>}
                  <span className="ml-auto text-xs text-muted">{fmtDate(x.created_at, true)}</span>
                </div>
                <p className="mt-1 text-sm">{x.body}</p>
                <div className="mt-1 flex gap-3 text-xs text-muted">
                  {x.link && <Link className="text-teal" href={x.link}>Open</Link>}
                  <span>Delivered: {x.delivery_log.map((d) => `${d.channel} (${d.result})`).join(", ") || "—"}</span>
                </div>
              </Card>
            ))}
        </div>
        <Card className="h-fit">
          <CardTitle>Preferences</CardTitle>
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-muted"><th className="py-1">Type</th><th>On</th><th>Email</th></tr></thead>
            <tbody>{prefs.data?.map((p) => (
              <tr key={p.category} className="border-t border-line">
                <td className="py-2 pr-2">{p.label}</td>
                <td><input type="checkbox" checked={p.enabled} onChange={(e) => savePref(p, { enabled: e.target.checked })} aria-label={`${p.label} on`} /></td>
                <td><input type="checkbox" checked={p.email} disabled={!p.enabled} onChange={(e) => savePref(p, { email: e.target.checked })} aria-label={`${p.label} email`} /></td>
              </tr>
            ))}</tbody>
          </table>
          <p className="mt-3 text-xs text-muted">Email goes to the family notification email set in Settings.</p>
        </Card>
      </div>
    </div>
  );
}
