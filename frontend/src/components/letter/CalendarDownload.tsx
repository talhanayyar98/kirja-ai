"use client";

/**
 * Downloads the letter's deadlines as a calendar file (.ics).
 *
 * Calendars usually sync to a cloud service, so the file keeps placeholders such as
 * [IBAN_1] unless the user asks for the real values (ADR-036).
 */
import { useState } from "react";

import { Button } from "@/components/common/Button";
import { ErrorAlert } from "@/components/common/ErrorAlert";
import { DownloadIcon } from "@/components/common/icons";
import {
  createCalendar,
  errorMessage,
  type LetterAnalysis,
  type Redaction,
} from "@/lib/api-client";
import { restoreCalendarTexts } from "@/lib/placeholders";

const FILE_NAME = "kirje-deadlines.ics";

type CalendarDownloadProps = {
  analysis: LetterAnalysis;
  redactions: Redaction[];
};

export function CalendarDownload({ analysis, redactions }: CalendarDownloadProps) {
  const [includeHidden, setIncludeHidden] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const restored = restoreCalendarTexts(analysis, redactions);
  // Without placeholders in the calendar's texts there is nothing to choose.
  const hasHiddenValues = JSON.stringify(restored) !== JSON.stringify(analysis);

  async function handleClick() {
    setFailure(null);
    try {
      saveFile(await createCalendar(includeHidden ? restored : analysis), FILE_NAME);
    } catch (error: unknown) {
      setFailure(errorMessage(error));
    }
  }

  return (
    <div className="flex flex-col gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
      {hasHiddenValues && (
        <label className="flex cursor-pointer gap-3 text-sm text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            checked={includeHidden}
            onChange={(event) => setIncludeHidden(event.target.checked)}
            className="mt-0.5 size-4 shrink-0 cursor-pointer accent-brand-600"
          />
          <span>
            Include the values hidden from the AI. Your calendar may sync them to a cloud service.
          </span>
        </label>
      )}
      <Button onClick={handleClick}>
        <DownloadIcon className="size-4.5" />
        Add deadlines to calendar (.ics)
      </Button>
      {failure !== null && <ErrorAlert message={failure} />}
    </div>
  );
}

/** Browsers only save a file that a link points at, so this makes one and follows it. */
function saveFile(file: Blob, name: string) {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
