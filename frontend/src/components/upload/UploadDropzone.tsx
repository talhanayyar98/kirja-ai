"use client";

/**
 * Drag-and-drop (and keyboard-accessible) file picker for a letter photo or PDF.
 *
 * The drop area is the <label> of a real file input. The input is visually hidden but
 * still focusable, so keyboard and screen-reader users get the browser's own file picker
 * (Enter or Space), and a click anywhere on the area opens it too. Dragging a file onto
 * the area is an extra, never the only way.
 */
import { useState, type ChangeEvent, type DragEvent } from "react";

import { CheckIcon, UploadIcon } from "@/components/common/icons";
import { LINK_STYLE } from "@/components/common/styles";

// Only narrows the picker's file list. Dropped files bypass it, and the backend judges
// the real type by the file's content (magic bytes), so nothing is validated here.
const ACCEPTED_TYPES = "application/pdf,image/png,image/jpeg,.pdf,.png,.jpg,.jpeg";

const BYTES_PER_KB = 1024;
const BYTES_PER_MB = 1024 * BYTES_PER_KB;

// The area's look in each state. Hover styles are left out while disabled, so the area
// does not invite a click that would do nothing.
const AREA_IDLE =
  "border-slate-300 bg-slate-50/60 hover:border-brand-400 hover:bg-brand-50/60 dark:border-slate-700 dark:bg-slate-900/40 dark:hover:border-brand-500 dark:hover:bg-brand-500/5";
const AREA_DRAG_OVER =
  "scale-[1.01] border-brand-500 bg-brand-50 shadow-lg shadow-brand-500/10 dark:border-brand-400 dark:bg-brand-500/10";
const AREA_DISABLED =
  "cursor-not-allowed border-slate-300 bg-slate-50/60 opacity-60 dark:border-slate-700 dark:bg-slate-900/40";

type UploadDropzoneProps = {
  file: File | null;
  onFileChange: (file: File) => void;
  disabled: boolean;
};

export function UploadDropzone({ file, onFileChange, disabled }: UploadDropzoneProps) {
  const [isDragOver, setIsDragOver] = useState(false);
  const [dropProblem, setDropProblem] = useState<string | null>(null);

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0];
    if (chosen) {
      setDropProblem(null);
      onFileChange(chosen);
    }
  }

  function handleDragOver(event: DragEvent<HTMLLabelElement>) {
    // Without preventDefault the browser refuses the drop and opens the file itself.
    event.preventDefault();
    if (!disabled) {
      setIsDragOver(true);
    }
  }

  function handleDragLeave(event: DragEvent<HTMLLabelElement>) {
    // dragleave also fires when the pointer moves onto a child element of the area.
    if (event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget)) {
      return;
    }
    setIsDragOver(false);
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setIsDragOver(false);
    if (disabled) {
      return;
    }
    const dropped = event.dataTransfer.files;
    if (dropped.length !== 1) {
      setDropProblem("Drop one file at a time.");
      return;
    }
    setDropProblem(null);
    onFileChange(dropped[0]);
  }

  const area = disabled
    ? AREA_DISABLED
    : `cursor-pointer ${isDragOver ? AREA_DRAG_OVER : AREA_IDLE}`;
  // The icon rises when the area is pointed at, and a little more while a file is held over it.
  const iconMotion = isDragOver
    ? "motion-safe:-translate-y-1.5 motion-safe:scale-110"
    : "motion-safe:group-hover:-translate-y-1";

  return (
    <div className="flex flex-col gap-3">
      <label
        htmlFor="letter-file"
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`group flex flex-col items-center gap-3 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition duration-200 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-brand-600 ${area}`}
      >
        <span
          aria-hidden="true"
          className={`flex size-14 items-center justify-center rounded-2xl bg-linear-to-br from-brand-500 to-cyan-500 text-white shadow-lg shadow-brand-500/30 transition-transform duration-300 ${iconMotion}`}
        >
          <UploadIcon className="size-7" />
        </span>
        <span className="text-lg font-semibold">
          Drop your letter here, or <span className={LINK_STYLE}>choose a file</span>
        </span>
        <span className="text-sm text-slate-600 dark:text-slate-400">
          PDF, PNG or JPEG. HEIC photos from iPhones are not supported: export them as JPEG.
        </span>
        <input
          id="letter-file"
          type="file"
          accept={ACCEPTED_TYPES}
          onChange={handleInputChange}
          disabled={disabled}
          className="sr-only"
        />
      </label>
      {/* aria-live announces the chosen file, so a screen-reader user knows the pick worked. */}
      <p aria-live="polite" className="text-sm">
        {file ? (
          <SelectedFile key={`${file.name}-${file.size}`} file={file} />
        ) : (
          <span className="text-slate-600 dark:text-slate-400">No file selected.</span>
        )}
      </p>
      {dropProblem && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {dropProblem}
        </p>
      )}
    </div>
  );
}

/** The chosen file as a chip. Keyed by the file, so it pops in again when the file changes. */
function SelectedFile({ file }: { file: File }) {
  return (
    <span className="inline-flex max-w-full items-center gap-2 rounded-full bg-emerald-50 py-1 pr-3.5 pl-1.5 text-emerald-900 ring-1 ring-emerald-200 ring-inset motion-safe:animate-pop-in dark:bg-emerald-500/10 dark:text-emerald-100 dark:ring-emerald-500/30">
      <span
        aria-hidden="true"
        className="flex size-5 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-white"
      >
        <CheckIcon className="size-3.5" />
      </span>
      <span className="sr-only">Selected: </span>
      <span className="truncate font-medium">{file.name}</span>
      <span className="shrink-0 text-emerald-700 dark:text-emerald-300">
        ({formatSize(file.size)})
      </span>
    </span>
  );
}

/** 2048 -> "2 KB", 3_250_000 -> "3.1 MB". Never "0 KB", which would look like an empty file. */
function formatSize(bytes: number): string {
  if (bytes < BYTES_PER_MB) {
    return `${Math.max(1, Math.round(bytes / BYTES_PER_KB))} KB`;
  }
  return `${(bytes / BYTES_PER_MB).toFixed(1)} MB`;
}
