"use client";

import { useApiWarmup } from "@/lib/useApiWarmup";

export function ApiStartupNotice() {
  const { status, retry } = useApiWarmup();

  if (status === "checking" || status === "ready") return null;

  return (
    <div
      role="status"
      className="w-full border-b border-border bg-muted px-4 py-2 text-center text-sm text-muted-foreground"
    >
      {status === "slow" ? (
        <span>Waking up the API — this can take up to a minute after it has been idle…</span>
      ) : (
        <span>
          The API is taking longer than expected to respond.{" "}
          <button type="button" onClick={retry} className="underline hover:text-foreground">
            Try again
          </button>
          .
        </span>
      )}
    </div>
  );
}
