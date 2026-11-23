/**
 * Client-side state for the current analysis. Kept in memory only, never in the URL or storage.
 *
 * The analysis response holds the placeholder mapping, which is the user's real personal
 * data (identity code, IBAN, names). A module-level variable lives exactly as long as the
 * tab's JavaScript does: moving from the upload page to /letter keeps it, and a reload or
 * closing the tab erases it. localStorage or sessionStorage would write it to disk, and a
 * URL would put it in the browser history (ADR-035).
 */
import { useSyncExternalStore } from "react";

import type { AnalyzeLetterResponse, OutputLanguage } from "./api-client";

export type CurrentLetter = {
  response: AnalyzeLetterResponse;
  // Kept with the response because the later calls (chat, reply draft) and the text
  // direction of the summary depend on it, and the response does not repeat it.
  outputLanguage: OutputLanguage;
};

let currentLetter: CurrentLetter | null = null;
const listeners = new Set<() => void>();

/** Replace the current letter with a newly analysed one. */
export function setCurrentLetter(letter: CurrentLetter): void {
  currentLetter = letter;
  for (const listener of listeners) {
    listener();
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getSnapshot(): CurrentLetter | null {
  return currentLetter;
}

// The server never holds a letter, so a server-rendered page always starts empty.
function getServerSnapshot(): null {
  return null;
}

/** The current letter, or null if none has been analysed in this tab. */
export function useCurrentLetter(): CurrentLetter | null {
  // useSyncExternalStore is React's way to read a value that lives outside React and
  // re-render when it changes.
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
