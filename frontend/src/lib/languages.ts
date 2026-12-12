/**
 * The languages Kirje can explain a letter in, as the backend's OutputLanguage lists them.
 *
 * One list for the upload form's picker and the home page's list of languages, so the two
 * always agree.
 */
import type { OutputLanguage } from "./api-client";

type LanguageName = {
  // The name in the language itself, so a speaker recognises it at once.
  native: string;
  // The English name, for everyone else.
  english: string;
};

// Typed as a Record so that a language added to the backend's OutputLanguage breaks the
// type check here until it has a name.
export const LANGUAGE_NAMES: Record<OutputLanguage, LanguageName> = {
  en: { native: "English", english: "English" },
  fi: { native: "Suomi", english: "Finnish" },
  sv: { native: "Svenska", english: "Swedish" },
  uk: { native: "Українська", english: "Ukrainian" },
  ru: { native: "Русский", english: "Russian" },
  et: { native: "Eesti", english: "Estonian" },
  ar: { native: "العربية", english: "Arabic" },
};

/** The codes in the order above. Object.keys types them as plain strings. */
export const OUTPUT_LANGUAGES = Object.keys(LANGUAGE_NAMES).filter(isOutputLanguage);

/** "Suomi (Finnish)", or just "English" when both names are the same. */
export function describeLanguage(code: OutputLanguage): string {
  const { native, english } = LANGUAGE_NAMES[code];
  return native === english ? native : `${native} (${english})`;
}

export function isOutputLanguage(value: string): value is OutputLanguage {
  return Object.hasOwn(LANGUAGE_NAMES, value);
}
