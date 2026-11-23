/**
 * Footer on every page: "Not legal advice. Always check with the agency."
 *
 * The root layout renders it, so no page can leave it out. Kirje explains what a letter
 * says; only the agency that sent it can decide what it means for the user's case.
 */
export function Disclaimer() {
  return (
    // mt-auto pushes the footer to the bottom of the flex-column body on short pages.
    <footer className="mt-auto border-t border-neutral-300 px-6 py-4 text-center text-sm text-neutral-700 dark:border-neutral-700 dark:text-neutral-300">
      <p>Not legal advice. Always check with the agency.</p>
    </footer>
  );
}
