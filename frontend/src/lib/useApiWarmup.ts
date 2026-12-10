"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const PER_ATTEMPT_TIMEOUT_MS = 5000;
// Render's free tier can take ~30-50s to wake a sleeping instance.
const RETRY_DELAYS_MS = [1000, 3000, 6000, 10000, 15000, 15000];

export type ApiWarmupStatus = "checking" | "ready" | "slow" | "timed_out";

async function pingHealth(): Promise<boolean> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), PER_ATTEMPT_TIMEOUT_MS);
  try {
    const res = await fetch(`${API_BASE_URL}/health`, { signal: controller.signal });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * Detects a slow/cold-starting API after idle (e.g. Render free-tier spin-up)
 * and retries a bounded number of times so the UI can show a clear waiting
 * state instead of looking broken.
 */
export function useApiWarmup() {
  const [status, setStatus] = useState<ApiWarmupStatus>("checking");
  const [attempt, setAttempt] = useState(0);

  const run = useCallback(async () => {
    setStatus("checking");
    for (let i = 0; i <= RETRY_DELAYS_MS.length; i++) {
      setAttempt(i);
      const ok = await pingHealth();
      if (ok) {
        setStatus("ready");
        return;
      }
      // Only show the "slow" banner once we've missed the first fast check —
      // most of the time the API is already warm and this never appears.
      if (i === 0) setStatus("slow");
      if (i < RETRY_DELAYS_MS.length) {
        await new Promise((resolve) => setTimeout(resolve, RETRY_DELAYS_MS[i]));
      }
    }
    setStatus("timed_out");
  }, []);

  useEffect(() => {
    // Deferred to a microtask: `run`'s setState calls must not happen
    // synchronously within the effect body (react-hooks/set-state-in-effect).
    Promise.resolve().then(() => run());
  }, [run]);

  return { status, attempt, retry: run };
}
