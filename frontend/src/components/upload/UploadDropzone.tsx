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

// Only narrows the picker's file list. Dropped files bypass it, and the backend judges
// the real type by the file's content (magic bytes), so nothing is validated here.
const ACCEPTED_TYPES = "application/pdf,image/png,image/jpeg,.pdf,.png,.jpg,.jpeg";

const BYTES_PER_KB = 1024;
const BYTES_PER_MB = 1024 * BYTES_PER_KB;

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

  const border = isDragOver
    ? "border-blue-700 bg-blue-50 dark:border-blue-400 dark:bg-blue-950"
    : "border-neutral-400 dark:border-neutral-600";
  const cursor = disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer";

  return (
    <div className="flex flex-col gap-2">
      <label
        htmlFor="letter-file"
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`flex flex-col items-center gap-2 rounded-lg border-2 border-dashed px-6 py-10 text-center focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-blue-700 ${border} ${cursor}`}
      >
        <span className="text-lg font-medium">Drop your letter here, or choose a file</span>
        <span className="text-sm text-neutral-700 dark:text-neutral-300">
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
        {file ? `Selected: ${file.name} (${formatSize(file.size)})` : "No file selected."}
      </p>
      {dropProblem && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {dropProblem}
        </p>
      )}
    </div>
  );
}

/** 2048 -> "2 KB", 3_250_000 -> "3.1 MB". Never "0 KB", which would look like an empty file. */
function formatSize(bytes: number): string {
  if (bytes < BYTES_PER_MB) {
    return `${Math.max(1, Math.round(bytes / BYTES_PER_KB))} KB`;
  }
  return `${(bytes / BYTES_PER_MB).toFixed(1)} MB`;
}
