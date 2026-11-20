/**
 * Home page. In Phase 0 it only shows whether the backend and its database are reachable;
 * the upload flow arrives in Phase 7.
 */
import { HealthStatus } from "@/components/common/HealthStatus";

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-8 px-6 py-16">
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold">Kirje</h1>
        <p className="text-lg">
          Kirje will help you understand official Finnish letters. This early build only checks that
          its services are running.
        </p>
      </header>
      <HealthStatus />
    </main>
  );
}
