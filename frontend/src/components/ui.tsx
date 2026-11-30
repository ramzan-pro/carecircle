"use client";
/* Small shadcn-style UI primitives (Tailwind). */
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { Loader2 } from "lucide-react";
import React from "react";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
  loading?: boolean;
};
export function Button({ variant = "primary", size = "md", loading, className, children, disabled, ...p }: BtnProps) {
  return (
    <button
      {...p}
      disabled={disabled || loading}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition disabled:opacity-50 disabled:cursor-not-allowed",
        size === "sm" ? "h-8 px-3 text-sm" : "h-10 px-4 text-sm",
        variant === "primary" && "bg-teal text-white hover:brightness-110",
        variant === "secondary" && "border border-line bg-white text-navy hover:bg-slate-50",
        variant === "ghost" && "text-navy hover:bg-slate-100",
        variant === "danger" && "border border-red-200 bg-white text-red-700 hover:bg-red-50",
        className,
      )}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  );
}

export function Card({ className, children, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div {...p} className={cn("rounded-lg border border-line bg-card p-5 shadow-sm", className)}>{children}</div>;
}

export function CardTitle({ children, action, className }: { children: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("mb-3 flex items-center justify-between gap-2", className)}>
      <h2 className="text-base font-semibold text-navy">{children}</h2>
      {action}
    </div>
  );
}

export function Badge({ tone = "slate", children, className }: { tone?: "slate" | "teal" | "amber" | "red" | "navy"; children: React.ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium",
        tone === "slate" && "bg-slate-100 text-slate-700",
        tone === "teal" && "bg-teal-soft text-teal",
        tone === "amber" && "bg-amber-soft text-amber-800",
        tone === "red" && "bg-red-soft text-red-700",
        tone === "navy" && "bg-navy text-white",
        className,
      )}
    >
      {children}
    </span>
  );
}

const field = "h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-teal focus:ring-2 focus:ring-teal/20";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...p }, ref) {
  return <input ref={ref} {...p} className={cn(field, className)} />;
});

export function Textarea({ className, ...p }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...p} className={cn(field, "h-auto min-h-20 py-2", className)} />;
}

export function Select({ className, children, ...p }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...p} className={cn(field, "pr-8", className)}>{children}</select>;
}

export function Field({ label, children, hint, className }: { label: string; children: React.ReactNode; hint?: string; className?: string }) {
  return (
    <label className={cn("block space-y-1", className)}>
      <span className="text-xs font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="block text-xs text-muted">{hint}</span>}
    </label>
  );
}

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-navy">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-md border border-dashed border-line p-6 text-center text-sm text-muted">{children}</div>;
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 p-6 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin" /> {label}
    </div>
  );
}

export function ErrorNote({ error }: { error: string | null }) {
  if (!error) return null;
  return <div className="rounded-md border border-red-200 bg-red-soft px-3 py-2 text-sm text-red-800">{error}</div>;
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/30 p-4" onMouseDown={onClose}>
      <div className={cn("my-8 w-full rounded-lg bg-white p-5 shadow-xl", wide ? "max-w-3xl" : "max-w-lg")} onMouseDown={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-semibold text-navy">{title}</h3>
          <button onClick={onClose} className="text-muted hover:text-navy" aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export const SOURCE_LABEL: Record<string, string> = {
  doctor_documented: "Doctor-documented",
  user_confirmed: "User-confirmed",
  extracted: "AI-extracted",
  user_reported: "User-reported",
};

export function SourceBadge({ source }: { source: string }) {
  const tone = source === "doctor_documented" ? "navy" : source === "user_confirmed" ? "teal" : source === "extracted" ? "amber" : "slate";
  return <Badge tone={tone}>{SOURCE_LABEL[source] ?? source}</Badge>;
}

export function FlagBadge({ flag }: { flag: string }) {
  if (flag === "low") return <Badge tone="amber">Below printed range</Badge>;
  if (flag === "high") return <Badge tone="amber">Above printed range</Badge>;
  if (flag === "in_range") return <Badge tone="teal">Within printed range</Badge>;
  return <Badge>No range to compare</Badge>;
}
