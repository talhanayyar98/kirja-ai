"use client";

/**
 * Shows whether the backend API and its database are reachable, using GET /health.
 *
 * A client component on purpose: the check runs in the user's browser, so it also proves
 * that the browser can reach the API (URL and CORS), which a server-side check would not.
 */
import { useEffect, useState } from "react";

import { SpinnerIcon } from "@/components/common/icons";
import { errorMessage, getHealth, type HealthResponse } from "@/lib/api-client";

type Status = HealthResponse["status"] | HealthResponse["db"];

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
        setState({ kind: "unreachable", message: errorMessage(error) });
      });
    return () => controller.abort();
  }, []);

  return (
    // A small strip rather than a card: it matters when something is wrong, not otherwise.
    <section
      aria-labelledby="health-heading"
      className="mx-auto flex flex-wrap items-center justify-center gap-x-4 gap-y-2 rounded-2xl border border-slate-200/80 bg-white/70 px-5 py-2.5 text-sm shadow-xs backdrop-blur-sm dark:border-slate-800 dark:bg-slate-900/50"
    >
      <h2 id="health-heading" className="font-medium text-slate-600 dark:text-slate-400">
        System status
      </h2>
      {/* aria-live announces the result to screen readers when it replaces "Checking". */}
      <div role="status" aria-live="polite">
        <StatusDetails state={state} />
      </div>
    </section>
  );
}

function StatusDetails({ state }: { state: HealthState }) {
  if (state.kind === "checking") {
    return (
      <p className="flex items-center gap-2">
        <SpinnerIcon className="size-4 text-brand-600" />
        Checking the backend…
      </p>
    );
  }
  if (state.kind === "unreachable") {
    return <p className="text-red-700 dark:text-red-400">Backend unreachable: {state.message}</p>;
  }
  return (
    <dl className="flex flex-wrap items-center gap-x-4 gap-y-1">
      <StatusItem term="Overall" status={state.health.status} />
      <StatusItem term="Database" status={state.health.db} />
    </dl>
  );
}

/** One part of the system and its status. A <div> may group them inside a <dl>. */
function StatusItem({ term, status }: { term: string; status: Status }) {
  return (
    <div className="flex items-center gap-2">
      <dt>{term}</dt>
      <dd>
        <StatusBadge status={status} />
      </dd>
    </div>
  );
}

/** The status is always visible text, so the state never depends on colour alone. */
function StatusBadge({ status }: { status: Status }) {
  const isOk = status === "ok";
  const colours = isOk
    ? "bg-emerald-50 text-emerald-800 ring-emerald-300 dark:bg-emerald-500/15 dark:text-emerald-200 dark:ring-emerald-500/30"
    : "bg-red-50 text-red-800 ring-red-300 dark:bg-red-500/15 dark:text-red-200 dark:ring-red-500/30";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${colours}`}
    >
      <span
        aria-hidden="true"
        className={`size-1.5 rounded-full ${isOk ? "bg-emerald-500" : "bg-red-500"}`}
      />
      {status}
    </span>
  );
}
