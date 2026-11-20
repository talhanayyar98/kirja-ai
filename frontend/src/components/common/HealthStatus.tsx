"use client";

/**
 * Shows whether the backend API and its database are reachable, using GET /health.
 *
 * A client component on purpose: the check runs in the user's browser, so it also proves
 * that the browser can reach the API (URL and CORS), which a server-side check would not.
 */
import { useEffect, useState } from "react";

import { getHealth, type HealthResponse } from "@/lib/api-client";

type HealthState =
  | { kind: "checking" }
  | { kind: "answered"; health: HealthResponse }
  | { kind: "unreachable"; message: string };

export function HealthStatus() {
  const [state, setState] = useState<HealthState>({ kind: "checking" });

  useEffect(() => {
    // Cancel the request if the component unmounts before the answer arrives.
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => setState({ kind: "answered", health }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        setState({ kind: "unreachable", message: describeError(error) });
      });
    return () => controller.abort();
  }, []);

  return (
    <section aria-labelledby="health-heading" className="rounded-lg border border-neutral-300 p-4">
      <h2 id="health-heading" className="text-lg font-medium">
        System status
      </h2>
      {/* aria-live announces the result to screen readers when it replaces "Checking". */}
      <div role="status" aria-live="polite" className="mt-3">
        <StatusDetails state={state} />
      </div>
    </section>
  );
}

function StatusDetails({ state }: { state: HealthState }) {
  if (state.kind === "checking") {
    return <p>Checking the backend…</p>;
  }
  if (state.kind === "unreachable") {
    return <p className="text-red-700 dark:text-red-400">Backend unreachable: {state.message}</p>;
  }
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
      <dt>Overall</dt>
      <dd>
        <StatusBadge healthy={state.health.status === "ok"} label={state.health.status} />
      </dd>
      <dt>Database</dt>
      <dd>
        <StatusBadge healthy={state.health.db === "ok"} label={state.health.db} />
      </dd>
    </dl>
  );
}

/** The label is always visible text, so the state never depends on colour alone. */
function StatusBadge({ healthy, label }: { healthy: boolean; label: string }) {
  const colours = healthy
    ? "bg-green-100 text-green-900 border-green-700"
    : "bg-red-100 text-red-900 border-red-700";
  return (
    <span className={`rounded border px-2 py-0.5 text-sm font-medium ${colours}`}>{label}</span>
  );
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "Unknown error.";
}
