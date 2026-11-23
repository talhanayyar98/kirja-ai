/**
 * Home page: what Kirje does, what happens to an uploaded file, and the upload form.
 *
 * A server component; only the form and the status check run in the browser.
 */
import { HealthStatus } from "@/components/common/HealthStatus";
import { UploadForm } from "@/components/upload/UploadForm";

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-8 px-6 py-12">
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold">Kirje</h1>
        <p className="text-lg">
          Upload an official Finnish letter to see what it says, what you need to do, and by when.
        </p>
      </header>
      <UploadForm />
      <PrivacyNote />
      <HealthStatus />
    </main>
  );
}

/** Written to match docs/PRIVACY.md; change both together. */
function PrivacyNote() {
  return (
    <section
      aria-labelledby="privacy-heading"
      className="rounded-lg border border-neutral-300 p-4 dark:border-neutral-700"
    >
      <h2 id="privacy-heading" className="text-lg font-medium">
        What happens to your file
      </h2>
      <ul className="mt-2 list-disc space-y-1 pl-6">
        <li>
          Kirje&apos;s server reads the text: the PDF&apos;s own text, or OCR run on the server. The
          file is not stored and is discarded once the answer is sent.
        </li>
        <li>
          Personal data such as identity codes, IBANs, names, addresses, email addresses and phone
          numbers is replaced with placeholders like [NAME_1]. Only this redacted text is sent to
          the AI service (Anthropic), which normally deletes it within 30 days.
        </li>
        <li>
          The real values come back only to this browser tab, so you can see them. Reloading or
          closing the tab erases them.
        </li>
        <li>Detection is automatic and can miss some personal data.</li>
      </ul>
    </section>
  );
}
