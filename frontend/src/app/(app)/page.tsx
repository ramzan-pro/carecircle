"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Activity, Apple, Bell, CalendarDays, ClipboardList, FileText, Play, Users } from "lucide-react";
import { fmtDate } from "@/lib/api";
import { runJob } from "@/lib/jobs";
import { useAction, useApi } from "@/lib/useApi";
import { Badge, Button, Card, CardTitle, Empty, ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";

type Dash = {
  members: number; pending_reviews: number; unread_notifications: number; active_recommendations: number;
  workflow_runs: number; menu_week: string | null;
  upcoming: { id: number; member: string; member_id: number; date: string; doctor: string | null; specialty: string | null; brief_id: number | null }[];
};

export default function Dashboard() {
  const { session } = useAuth();
  const { data, error, loading, reload } = useApi<Dash>("/api/dashboard");
  const daily = useAction();
  const prep = useAction();
  const router = useRouter();

  if (loading && !data) return <Spinner />;
  const stats = [
    { label: "Family members", value: data?.members ?? 0, href: "/family", icon: Users },
    { label: "Documents to review", value: data?.pending_reviews ?? 0, href: "/documents", icon: FileText },
    { label: "Food suggestions", value: data?.active_recommendations ?? 0, href: "/nutrition", icon: Apple },
    { label: "Unread notifications", value: data?.unread_notifications ?? 0, href: "/notifications", icon: Bell },
  ];

  return (
    <div>
      <PageHeader
        title={`Welcome, ${session?.user.full_name.split(" ")[0] ?? ""}`}
        subtitle="Your family's health records, visit summaries, food guidance and reminders in one place."
        action={
          <Button variant="secondary" loading={daily.busy}
            onClick={() => daily.run(async () => { await runJob("/api/workflows/daily/run"); await reload(); })}>
            <Play className="h-4 w-4" /> Run today&apos;s agents now
          </Button>
        }
      />
      <ErrorNote error={error || daily.error || prep.error} />
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        {stats.map(({ label, value, href, icon: Icon }) => (
          <Link key={label} href={href}>
            <Card className="transition hover:border-teal">
              <Icon className="mb-2 h-5 w-5 text-teal" />
              <div className="text-2xl font-bold text-navy">{value}</div>
              <div className="text-xs text-muted">{label}</div>
            </Card>
          </Link>
        ))}
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Card className="md:col-span-2">
          <CardTitle action={<Link href="/visits" className="text-sm text-teal">All visits</Link>}>
            <span className="inline-flex items-center gap-2"><CalendarDays className="h-4 w-4" /> Upcoming doctor visits</span>
          </CardTitle>
          {!data?.upcoming.length ? <Empty>No upcoming visits. <Link className="text-teal" href="/visits">Add one</Link>.</Empty> : (
            <ul className="divide-y divide-line">
              {data.upcoming.map((v) => (
                <li key={v.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="font-medium text-navy">{v.member} · {v.specialty ?? "Doctor"}</div>
                    <div className="text-sm text-muted">{fmtDate(v.date)}{v.doctor ? ` · ${v.doctor}` : ""}</div>
                  </div>
                  {v.brief_id ? (
                    <Link href={`/briefs/${v.brief_id}`}><Button size="sm" variant="secondary"><ClipboardList className="h-4 w-4" /> Open discussion points</Button></Link>
                  ) : (
                    <Button size="sm" loading={prep.busy}
                      onClick={() => prep.run(async () => {
                        const r = await runJob<{ brief_id: number }>("/api/briefs/prepare", { member_id: v.member_id, visit_id: v.id });
                        router.push(`/briefs/${r.brief_id}`);
                      })}>
                      <ClipboardList className="h-4 w-4" /> Prepare discussion points
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <div className="space-y-4">
          <Card>
            <CardTitle>This week&apos;s menu</CardTitle>
            {data?.menu_week ? (
              <p className="text-sm">Menu for the week of <b>{fmtDate(data.menu_week)}</b> is ready. <Link className="text-teal" href="/menu">Open menu</Link></p>
            ) : (
              <p className="text-sm text-muted">No menu yet. <Link className="text-teal" href="/menu">Create this week&apos;s family menu</Link>.</p>
            )}
          </Card>
          <Card>
            <CardTitle>Agent activity</CardTitle>
            <p className="text-sm text-muted"><Activity className="mr-1 inline h-4 w-4" />{data?.workflow_runs ?? 0} workflow runs recorded with every tool call.</p>
            <Link href="/agents" className="mt-2 inline-block text-sm text-teal">View execution log</Link>
          </Card>
          <Card>
            <CardTitle>Quick actions</CardTitle>
            <div className="flex flex-col gap-2 text-sm">
              <Link className="text-teal" href="/documents">Upload a prescription or report</Link>
              <Link className="text-teal" href="/briefs">Prepare discussion points for a doctor visit</Link>
              <Link className="text-teal" href="/family">Update the family tree</Link>
            </div>
            <div className="mt-3"><Badge tone="slate">Not an AI doctor</Badge></div>
          </Card>
        </div>
      </div>
    </div>
  );
}
