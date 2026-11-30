"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity, Apple, Bell, CalendarDays, ClipboardList, FileText, HeartPulse, Info, LayoutDashboard, LogOut, Menu as MenuIcon,
  Settings, Users, UtensilsCrossed, X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { cn, Spinner } from "./ui";

// `info` is shown from the ⓘ icon next to each menu item (hover on computers, tap on phones).
const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard,
    info: "Your home page. See upcoming doctor visits, documents waiting for your check, new food suggestions and reminders at a glance." },
  { href: "/family", label: "Family & tree", icon: Users,
    info: "Add each family member and relatives such as grandparents, then link them as parents, children or spouses. Health problems you record here become family history." },
  { href: "/visits", label: "Doctor visits", icon: CalendarDays,
    info: "Save upcoming and past doctor visits. After a visit, write down what the doctor said and the follow-up date so you get a reminder." },
  { href: "/briefs", label: "Discussion Points for Doctor", icon: ClipboardList,
    info: "Before seeing a doctor, get a list of points to discuss, made from the member's medicines, test results, past visits and family health problems. Download it to show the doctor." },
  { href: "/documents", label: "Documents", icon: FileText,
    info: "Upload prescriptions and test reports (photo or PDF). The app reads them, including Urdu, you check the details, and only then are they saved to the member's history." },
  { href: "/nutrition", label: "Nutrition", icon: Apple,
    info: "Food suggestions based on test results and the medicines a doctor prescribed, plus foods to keep apart from some medicines. Not a replacement for your doctor's advice." },
  { href: "/menu", label: "Weekly menu", icon: UtensilsCrossed,
    info: "A 7-day home-cooked menu the whole family can eat, with notes for children, elders and allergies, and a grocery list." },
  { href: "/notifications", label: "Notifications", icon: Bell,
    info: "Reminders and updates: doctor appointments, follow-ups, medicine times, the weekly menu and weather precautions. Choose which ones you want." },
  { href: "/agents", label: "Agent activity", icon: Activity,
    info: "Behind the scenes: a log of what the app's AI helpers did and when. Useful to see how a result or suggestion was made." },
  { href: "/settings", label: "Settings", icon: Settings,
    info: "Family details such as city (for weather), cuisine and menu day, the notification email, AI connection status and a log of changes." },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { session, loading, logout } = useAuth();
  const router = useRouter();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [infoOpen, setInfoOpen] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !session) router.replace("/login");
  }, [loading, session, router]);

  useEffect(() => {
    if (!session) return;
    api<{ unread_notifications: number }>("/api/dashboard").then((d) => setUnread(d.unread_notifications)).catch(() => {});
  }, [session, path]);

  // close the phone menu and any open explanation when the page changes (reset during render, no effect)
  const [shownPath, setShownPath] = useState(path);
  if (path !== shownPath) {
    setShownPath(path);
    setOpen(false);
    setInfoOpen(null);
  }

  if (loading || !session) return <Spinner />;

  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <div className="min-h-screen md:flex">
      <aside className={cn("no-print fixed inset-y-0 left-0 z-40 w-64 transform border-r border-line bg-white transition md:static md:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-16 items-center gap-2 border-b border-line px-5">
          <HeartPulse className="h-6 w-6 text-teal" />
          <div>
            <div className="text-sm font-bold text-navy">CareCircle</div>
            <div className="text-xs text-muted">Family Health Companion</div>
          </div>
          <button className="ml-auto md:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>
        </div>
        <nav className="max-h-[calc(100vh-11rem)] space-y-0.5 overflow-y-auto p-3 md:max-h-none md:overflow-visible">
          {NAV.map(({ href, label, icon: Icon, info }) => (
            <div key={href} className="group/item relative">
              <div className={cn("flex items-center rounded-md",
                active(href) ? "bg-teal-soft font-semibold text-teal" : "text-slate-700 hover:bg-slate-50")}>
                <Link href={href} className="flex min-w-0 flex-1 items-center gap-3 py-2 pl-3 text-sm">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="flex-1">{label}</span>
                  {href === "/notifications" && unread > 0 && (
                    <span className="rounded-full bg-teal px-1.5 text-xs text-white">{unread}</span>
                  )}
                </Link>
                <button type="button" aria-label={`What is “${label}”?`} aria-expanded={infoOpen === href}
                  onClick={() => setInfoOpen(infoOpen === href ? null : href)}
                  className="peer rounded p-2 text-slate-400 hover:text-teal focus-visible:text-teal focus-visible:outline-2 focus-visible:outline-teal">
                  <Info className="h-3.5 w-3.5" />
                </button>
                {/* computer: tooltip to the right on hover or keyboard focus */}
                <div role="tooltip"
                  className="pointer-events-none invisible absolute left-full top-0 z-50 ml-2 hidden w-72 rounded-md border border-line bg-white p-3 text-xs font-normal leading-relaxed text-slate-700 opacity-0 shadow-lg transition md:block peer-hover:visible peer-hover:opacity-100 peer-focus-visible:visible peer-focus-visible:opacity-100">
                  <div className="mb-1 font-semibold text-navy">{label}</div>
                  {info}
                </div>
              </div>
              {/* phone (and tap on computer): explanation opens under the item */}
              {infoOpen === href && (
                <div className="mx-1 mb-1 mt-0.5 rounded-md bg-slate-50 p-2.5 text-xs leading-relaxed text-slate-700">
                  {info}
                </div>
              )}
            </div>
          ))}
        </nav>
        <div className="absolute bottom-0 w-full border-t border-line p-4 text-xs text-muted">
          <div className="truncate font-medium text-navy">{session.family.name}</div>
          <div className="truncate">{session.user.email}</div>
          <button onClick={logout} className="mt-2 inline-flex items-center gap-1 text-slate-600 hover:text-navy">
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/20 md:hidden" onClick={() => setOpen(false)} />}
      <div className="min-w-0 flex-1">
        <header className="no-print flex h-14 items-center gap-3 border-b border-line bg-white px-4 md:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open menu"><MenuIcon className="h-5 w-5" /></button>
          <span className="font-semibold text-navy">CareCircle</span>
        </header>
        {session.family.is_synthetic && (
          <div className="no-print border-b border-amber-200 bg-amber-soft px-4 py-1.5 text-center text-xs text-amber-900">
            Synthetic demo family — all people, values and documents are made up and are not real diagnoses.
          </div>
        )}
        <main className="mx-auto max-w-6xl p-4 md:p-8">{children}</main>
        <footer className="no-print px-8 pb-6 text-center text-xs text-muted">
          CareCircle is a health-records and wellness tool, not a doctor. It does not diagnose, prescribe or change treatment.
        </footer>
      </div>
    </div>
  );
}
