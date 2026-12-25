/** The chosen file as a chip. Keyed by the file, so it pops in again when the file changes. */
import { CheckIcon } from "@/components/common/icons";

const BYTES_PER_KB = 1024;
const BYTES_PER_MB = 1024 * BYTES_PER_KB;

export function SelectedFile({ file }: { file: File }) {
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
