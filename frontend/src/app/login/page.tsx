"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { HeartPulse, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Button, Card, ErrorNote, Field, Input } from "@/components/ui";
import { useAction } from "@/lib/useApi";

export default function LoginPage() {
  const { login, demo } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const demoAction = useAction();

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <HeartPulse className="h-7 w-7 text-teal" />
          <div>
            <h1 className="text-lg font-bold text-navy">CareCircle</h1>
            <p className="text-xs text-muted">Family Health Companion · One family. One health history.</p>
          </div>
        </div>
        <div className="mb-5 rounded-md border border-teal/30 bg-teal-soft/50 p-3">
          <Button className="w-full" loading={demoAction.busy}
            onClick={() => demoAction.run(async () => { await demo(); router.push("/"); })}>
            <Sparkles className="h-4 w-4" /> Try the demo — no sign-up
          </Button>
          <p className="mt-2 text-xs text-muted">
            Opens your own copy of a made-up family (the Khans) with sample records and prescriptions. Nothing is real; your copy is deleted after 24 hours.
          </p>
          <ErrorNote error={demoAction.error} />
        </div>
        <div className="mb-4 flex items-center gap-3 text-xs text-muted"><span className="h-px flex-1 bg-line" />or sign in<span className="h-px flex-1 bg-line" /></div>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              await login(email, password);
              router.push("/");
            });
          }}
        >
          <Field label="Email"><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></Field>
          <Field label="Password"><Input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></Field>
          <ErrorNote error={error} />
          <Button className="w-full" variant="secondary" loading={busy}>Sign in</Button>
        </form>
        <p className="mt-4 text-center text-sm text-muted">
          New family? <Link href="/register" className="font-medium text-teal">Create an account</Link>
        </p>
      </Card>
    </div>
  );
}
