/**
 * Footer on every page: "Not legal advice. Always check with the agency."
 *
 * The root layout renders it, so no page can leave it out. Kirje explains what a letter
 * says; only the agency that sent it can decide what it means for the user's case.
 */
import { InfoIcon } from "@/components/common/icons";
import { LogoMark } from "@/components/common/Logo";

export function Disclaimer() {
  return (
    // mt-auto pushes the footer to the bottom of the flex-column body on short pages.
    <footer className="mt-auto border-t border-slate-200/80 bg-white/60 px-6 py-5 text-sm text-slate-600 backdrop-blur-sm dark:border-slate-800 dark:bg-slate-950/40 dark:text-slate-400">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 text-center sm:flex-row sm:text-left">
        <p className="flex items-center gap-2">
          <LogoMark className="size-6" />
          <span>
            <span className="font-semibold text-slate-800 dark:text-slate-200">Kirje</span> is
            Finnish for &ldquo;letter&rdquo;.
          </span>
        </p>
        <p className="flex items-center gap-1.5 font-medium text-slate-800 dark:text-slate-200">
          <InfoIcon className="size-4 shrink-0 text-brand-600 dark:text-brand-400" />
          Not legal advice. Always check with the agency.
        </p>
      </div>
    </footer>
  );
}
