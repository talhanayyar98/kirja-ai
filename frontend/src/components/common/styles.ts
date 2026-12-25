/**
 * Tailwind classes for things that must look the same wherever they appear.
 */

/** A card raised off the page background: every section, the upload form and the notes. */
export const SURFACE_STYLE =
  "rounded-2xl border border-slate-200/80 bg-white/80 shadow-sm shadow-slate-900/[0.04] backdrop-blur-sm dark:border-slate-800 dark:bg-slate-900/60";

/** The outline that marks keyboard focus on everything that can be pressed or typed in. */
export const FOCUS_STYLE =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600";

/** Text fields and drop-downs. The outline marks keyboard focus like the buttons' does. */
export const INPUT_STYLE = `rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 shadow-xs transition-colors hover:border-slate-400 focus-visible:border-brand-500 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:hover:border-slate-600 ${FOCUS_STYLE}`;

/** Links in the app's colour. Underlined, so they still look like links without the colour. */
export const LINK_STYLE =
  "font-medium text-brand-700 underline decoration-brand-300 underline-offset-4 transition-colors hover:text-brand-900 hover:decoration-brand-600 dark:text-brand-300 dark:decoration-brand-700 dark:hover:text-brand-200 dark:hover:decoration-brand-400";

/** A sheet of paper: the letter itself and the drafts, told apart from Kirje's own words. */
export const PAPER_STYLE =
  "rounded-xl bg-white px-5 py-4 shadow-inner ring-1 ring-slate-200 dark:bg-slate-950/60 dark:ring-slate-800";

/** An amber box for what to keep in mind: a warning, a refusal, the reply draft's notice. */
export const NOTICE_STYLE =
  "rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-amber-950 dark:border-amber-800/70 dark:bg-amber-950/40 dark:text-amber-100";
