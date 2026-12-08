/** Why a request failed. role="alert" makes screen readers announce it as soon as it appears. */
export function ErrorAlert({ message }: { message: string }) {
  return (
    <p role="alert" className="text-red-700 dark:text-red-400">
      {message}
    </p>
  );
}
