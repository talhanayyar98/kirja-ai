"use client";

/**
 * Results page: summary, deadlines, amounts, actions, letter text and chat.
 *
 * A client component because the analysis exists only in this tab's memory
 * (lib/letter-store.ts, ADR-035): the server has nothing to render. Opening or reloading
 * the page without a letter therefore shows a way back to the upload page.
 *
 * So far it shows the summary card; the other sections are built later in Phase 7.
 */
import Link from "next/link";

import { SummaryCard } from "@/components/letter/SummaryCard";
import { useCurrentLetter } from "@/lib/letter-store";

export default function LetterPage() {
  const letter = useCurrentLetter();

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-12">
      <header className="flex flex-wrap items-baseline justify-between gap-4">
        <h1 className="text-3xl font-semibold">Your letter</h1>
        <Link href="/" className="text-blue-700 underline dark:text-blue-400">
          Analyse another letter
        </Link>
      </header>
      {letter === null ? (
        <NoLetter />
      ) : (
        <SummaryCard response={letter.response} outputLanguage={letter.outputLanguage} />
      )}
    </main>
  );
}

function NoLetter() {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-xl font-semibold">No letter to show</h2>
      <p>
        Kirje keeps the analysis only in this browser tab&apos;s memory, so reloading the page or
        opening it in a new tab clears it. Upload the letter again to see its analysis.
      </p>
    </section>
  );
}
