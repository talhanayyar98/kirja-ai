/** Why a request failed. role="alert" makes screen readers announce it as soon as it appears. */
import { AlertIcon } from "@/components/common/icons";

export function ErrorAlert({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-red-800 motion-safe:animate-pop-in dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200"
    >
      <AlertIcon className="mt-0.5 size-5 shrink-0" />
      <p>{message}</p>
    </div>
  );
}
