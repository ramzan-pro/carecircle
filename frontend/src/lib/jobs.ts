import { api } from "./api";

type Job<T> = { id: string; status: "running" | "done" | "failed"; result: T | null; error: string | null };

/** Start a long agent workflow (returns {job_id}) and wait until it finishes. */
export async function runJob<T = Record<string, unknown>>(path: string, json?: unknown, timeoutMs = 5 * 60_000): Promise<T> {
  const { job_id } = await api<{ job_id: string }>(path, { method: "POST", json });
  const started = Date.now();
  let wait = 1200;
  for (;;) {
    await new Promise((r) => setTimeout(r, wait));
    wait = Math.min(wait + 300, 2500);
    const j = await api<Job<T>>(`/api/jobs/${job_id}`);
    if (j.status === "done") return j.result as T;
    if (j.status === "failed") throw new Error(j.error || "Something went wrong. Please try again.");
    if (Date.now() - started > timeoutMs) throw new Error("This is taking longer than expected. Please check again in a minute.");
  }
}
