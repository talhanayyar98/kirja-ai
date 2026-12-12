/**
 * Home page: what Kirje does, the upload form, what happens to an uploaded file, and
 * whether the backend is up.
 *
 * A server component; only the form and the status check run in the browser.
 */
import type { ReactNode } from "react";

import { HealthStatus } from "@/components/common/HealthStatus";
import {
  CalendarIcon,
  ChatIcon,
  ChecklistIcon,
  FileIcon,
  InfoIcon,
  LockIcon,
  MonitorIcon,
  ShieldIcon,
  SparklesIcon,
} from "@/components/common/icons";
import { IconTile, type Tone } from "@/components/common/IconTile";
import { SURFACE_STYLE } from "@/components/common/styles";
import { UploadForm } from "@/components/upload/UploadForm";
import { LANGUAGE_NAMES, OUTPUT_LANGUAGES } from "@/lib/languages";

export default function HomePage() {
  return (
    <main className="stagger mx-auto flex w-full max-w-5xl flex-1 flex-col gap-14 px-6 pt-12 pb-16 sm:pt-16">
      <Hero />
      <UploadCard />
      <Features />
      <PrivacyNote />
      <HealthStatus />
    </main>
  );
}

function Hero() {
  return (
    <header className="mx-auto flex max-w-3xl flex-col items-center gap-6 text-center motion-safe:animate-fade-up">
      <p className="inline-flex items-center gap-2 rounded-full border border-brand-200 bg-white/70 px-3.5 py-1 text-sm font-medium text-brand-800 shadow-xs backdrop-blur-sm dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-200">
        <SparklesIcon className="size-4" />
        Official Finnish letters, explained
      </p>
      <h1 className="text-4xl font-bold tracking-tight text-balance sm:text-6xl">
        Know what your letter says,{" "}
        {/* Large, bold text: the gradient's lightest end still has 3:1 contrast (WCAG AA). */}
        <span className="bg-linear-to-r from-brand-700 via-brand-600 to-cyan-600 bg-clip-text text-transparent dark:from-brand-300 dark:via-brand-400 dark:to-cyan-300">
          what to do, and by when
        </span>
      </h1>
      <p className="max-w-2xl text-lg text-pretty text-slate-600 dark:text-slate-300">
        Upload a photo or PDF of a letter from Vero, Kela, Migri, Traficom or any other Finnish
        office. Kirje explains it in plain language, in the language you choose:
      </p>
      <ul aria-label="Languages" className="flex flex-wrap justify-center gap-2">
        {OUTPUT_LANGUAGES.map((code) => (
          // lang lets a screen reader pronounce each name in its own language.
          <li
            key={code}
            lang={code}
            dir="auto"
            className="rounded-full border border-slate-200 bg-white/70 px-3 py-1 text-sm text-slate-700 shadow-xs backdrop-blur-sm dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-300"
          >
            {LANGUAGE_NAMES[code].native}
          </li>
        ))}
      </ul>
    </header>
  );
}

/** The form on a card with a thin gradient rim, so the one thing to do here stands out. */
function UploadCard() {
  return (
    <section
      aria-label="Upload a letter"
      className="mx-auto w-full max-w-2xl rounded-3xl bg-linear-to-br from-brand-400/50 via-cyan-300/40 to-slate-200/40 p-px shadow-xl shadow-brand-900/10 motion-safe:animate-fade-up dark:from-brand-500/40 dark:via-cyan-500/20 dark:to-slate-700/40"
    >
      <div className="rounded-[calc(1.5rem-1px)] bg-white/90 p-5 backdrop-blur sm:p-8 dark:bg-slate-900/85">
        <UploadForm />
      </div>
    </section>
  );
}

type Feature = {
  title: string;
  text: string;
  icon: ReactNode;
  tone: Tone;
};

// What the results page offers, in the words of the README.
const FEATURES: Feature[] = [
  {
    title: "A plain-language summary",
    text: "What the letter is about and who sent it, in your language.",
    icon: <SparklesIcon />,
    tone: "brand",
  },
  {
    title: "Deadlines, amounts and actions",
    text: "Each one linked to the sentence in the letter it came from, and checked against it.",
    icon: <ChecklistIcon />,
    tone: "emerald",
  },
  {
    title: "Answers with sources",
    text: "Ask follow-up questions. Answers come only from your letter and public agency guidance, and Kirje says so when it does not know.",
    icon: <ChatIcon />,
    tone: "violet",
  },
  {
    title: "A calendar file and a reply draft",
    text: "Add the deadlines to your calendar, and get a draft reply or checklist in Finnish.",
    icon: <CalendarIcon />,
    tone: "rose",
  },
];

function Features() {
  return (
    <section
      aria-labelledby="features-heading"
      className="flex flex-col gap-6 motion-safe:animate-fade-up"
    >
      <h2 id="features-heading" className="text-center text-2xl font-bold tracking-tight">
        What you get
      </h2>
      <ul className="grid gap-4 sm:grid-cols-2">
        {FEATURES.map(({ title, text, icon, tone }) => (
          <li key={title} className={`flex gap-4 p-5 ${SURFACE_STYLE}`}>
            <IconTile tone={tone}>{icon}</IconTile>
            <div className="flex flex-col gap-1">
              <h3 className="font-semibold">{title}</h3>
              <p className="text-sm text-slate-600 dark:text-slate-400">{text}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Written to match docs/PRIVACY.md; change both together. */
function PrivacyNote() {
  return (
    <section
      aria-labelledby="privacy-heading"
      className={`flex flex-col gap-5 p-6 motion-safe:animate-fade-up sm:p-8 ${SURFACE_STYLE}`}
    >
      <div className="flex items-center gap-3">
        <IconTile tone="emerald">
          <ShieldIcon />
        </IconTile>
        <h2 id="privacy-heading" className="text-xl font-bold tracking-tight">
          What happens to your file
        </h2>
      </div>
      <ul className="grid gap-x-8 gap-y-5 md:grid-cols-2">
        <PrivacyPoint icon={<FileIcon className="size-4.5" />}>
          Kirje&apos;s server reads the text: the PDF&apos;s own text, or OCR run on the server. The
          file is not stored and is discarded once the answer is sent.
        </PrivacyPoint>
        <PrivacyPoint icon={<LockIcon className="size-4.5" />}>
          Personal data such as identity codes, IBANs, names, addresses, email addresses and phone
          numbers is replaced with placeholders like [NAME_1]. Only this redacted text is sent to
          the AI service (Anthropic), which normally deletes it within 30 days.
        </PrivacyPoint>
        <PrivacyPoint icon={<MonitorIcon className="size-4.5" />}>
          The real values come back only to this browser tab, so you can see them. Reloading or
          closing the tab erases them.
        </PrivacyPoint>
        <PrivacyPoint icon={<InfoIcon className="size-4.5" />}>
          Detection is automatic and can miss some personal data.
        </PrivacyPoint>
      </ul>
    </section>
  );
}

function PrivacyPoint({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <li className="flex gap-3 text-slate-700 dark:text-slate-300">
      <span
        aria-hidden="true"
        className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
      >
        {icon}
      </span>
      <span>{children}</span>
    </li>
  );
}
