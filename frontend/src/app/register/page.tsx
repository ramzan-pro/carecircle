"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { Button, Card, ErrorNote, Field, Input } from "@/components/ui";
import { useAction } from "@/lib/useApi";

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [f, setF] = useState({ family_name: "", full_name: "", email: "", password: "" });
  const { busy, error, run } = useAction();
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <h1 className="mb-1 text-lg font-bold text-navy">Create your CareCircle family account</h1>
        <p className="mb-5 text-xs text-muted">One login for the family. You can add each member afterwards.</p>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { await register(f); router.push("/family"); }); }}>
          <Field label="Family name"><Input required value={f.family_name} onChange={set("family_name")} placeholder="e.g. Khan Family" /></Field>
          <Field label="Your name"><Input required value={f.full_name} onChange={set("full_name")} /></Field>
          <Field label="Email"><Input type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></Field>
          <Field label="Password" hint="At least 8 characters"><Input type="password" required minLength={8} value={f.password} onChange={set("password")} autoComplete="new-password" /></Field>
          <ErrorNote error={error} />
          <Button className="w-full" loading={busy}>Create account</Button>
        </form>
        <p className="mt-4 text-center text-sm text-muted">Already registered? <Link href="/login" className="font-medium text-teal">Sign in</Link></p>
      </Card>
    </div>
  );
}
