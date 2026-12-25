/** What the server does with the letter, and for how long it has been at it. */
import { useEffect, useState, type ReactNode } from "react";

import {
  FileIcon,
  LockIcon,
  ShieldIcon,
  SparklesIcon,
  SpinnerIcon,
} from "@/components/common/icons";
import { IconTile } from "@/components/common/IconTile";

// What app/pipeline.py does, in order. The backend answers in one response, so the page
// cannot know which step is running; it lists them all instead of faking a progress bar.
const PROCESSING_STEPS: { text: string; icon: ReactNode }[] = [
  {
    text: "Reading the text: the PDF's own text, or OCR on the server",
    icon: <FileIcon />,
  },
  { text: "Replacing personal data with placeholders", icon: <LockIcon /> },
  { text: "Analysing the redacted text with AI", icon: <SparklesIcon /> },
  { text: "Checking every date, amount and quote against the letter", icon: <ShieldIcon /> },
];

export function ProcessingSteps({ startedAt }: { startedAt: number }) {
  const elapsedSeconds = useElapsedSeconds(startedAt);
  return (
    <section
      aria-labelledby="processing-heading"
      className="rounded-2xl border border-brand-200 bg-brand-50/70 p-5 motion-safe:animate-fade-up dark:border-brand-500/30 dark:bg-brand-500/10"
    >
      {/* Not a live region: the counter would interrupt a screen reader every second. */}
      <div className="flex items-center gap-2.5">
        <SpinnerIcon className="size-5 text-brand-600 dark:text-brand-400" />
        <h2 id="processing-heading" className="font-semibold">
          Analysing your letter
        </h2>
      </div>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        <span className="tabular-nums">{elapsedSeconds}</span> s so far. The server works through
        these steps:
      </p>
      {/* An <ol>: the order is still announced, though the numbers are not drawn. */}
      <ol className="mt-4 grid gap-3 sm:grid-cols-2">
        {PROCESSING_STEPS.map(({ text, icon }) => (
          <li key={text} className="flex items-center gap-3 text-sm">
            <IconTile tone="brand">{icon}</IconTile>
            {text}
          </li>
        ))}
      </ol>
    </section>
  );
}

function useElapsedSeconds(startedAt: number): number {
  const [now, setNow] = useState(startedAt);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return Math.floor((now - startedAt) / 1000);
}
