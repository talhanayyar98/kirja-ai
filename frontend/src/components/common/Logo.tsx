/**
 * Kirje's logo: a letter with a tick, for "a letter you have understood".
 *
 * The gradient is the tile's CSS background rather than an SVG gradient, because an SVG
 * gradient needs an id, and the logo appears several times on a page (header, footer,
 * chat). app/icon.svg is the same drawing as the browser tab's icon.
 */

/** The mark alone. Decorative: wherever it appears, the name or a heading is next to it. */
export function LogoMark({ className }: { className: string }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center rounded-[28%] bg-linear-to-br from-brand-500 via-brand-600 to-cyan-500 text-white shadow-sm shadow-brand-600/30 ring-1 ring-white/20 ring-inset ${className}`}
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.9}
        strokeLinecap="round"
        strokeLinejoin="round"
        focusable="false"
        className="size-[72%]"
      >
        <rect x="2.5" y="5" width="17" height="12.5" rx="2.2" />
        <path d="m3.5 6.5 7.5 5.5 7.5-5.5" />
        <circle cx="18" cy="17.5" r="4.6" fill="white" stroke="none" />
        <path d="m16 17.6 1.4 1.4 2.6-2.8" className="stroke-brand-600" strokeWidth={1.7} />
      </svg>
    </span>
  );
}

/** The mark and the name, as the header shows them. */
export function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark className="size-9" />
      <span className="text-xl font-bold tracking-tight">Kirje</span>
    </span>
  );
}
