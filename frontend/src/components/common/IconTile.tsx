/**
 * An icon on a rounded, tinted square: the mark beside each section heading and feature.
 *
 * Each kind of content has its own tone (deadlines rose, actions emerald, and so on), so
 * the results page can be scanned by colour. The headings say the same, so nothing
 * depends on the colour alone.
 */
import type { ReactNode } from "react";

export type Tone = "brand" | "rose" | "emerald" | "cyan" | "violet" | "amber" | "slate";

// Whole class names, not built from the tone's name: Tailwind only generates the classes
// it finds written out in the source.
const TONE_STYLES: Record<Tone, string> = {
  brand: "bg-brand-100 text-brand-700 ring-brand-200 dark:bg-brand-500/15 dark:text-brand-300",
  rose: "bg-rose-100 text-rose-700 ring-rose-200 dark:bg-rose-500/15 dark:text-rose-300",
  emerald:
    "bg-emerald-100 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300",
  cyan: "bg-cyan-100 text-cyan-700 ring-cyan-200 dark:bg-cyan-500/15 dark:text-cyan-300",
  violet:
    "bg-violet-100 text-violet-700 ring-violet-200 dark:bg-violet-500/15 dark:text-violet-300",
  amber: "bg-amber-100 text-amber-700 ring-amber-200 dark:bg-amber-500/15 dark:text-amber-300",
  slate: "bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-500/15 dark:text-slate-300",
};

type IconTileProps = {
  tone: Tone;
  children: ReactNode;
};

export function IconTile({ tone, children }: IconTileProps) {
  return (
    <span
      aria-hidden="true"
      className={`flex size-10 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset dark:ring-white/10 ${TONE_STYLES[tone]}`}
    >
      {children}
    </span>
  );
}
