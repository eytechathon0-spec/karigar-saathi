import { BackendStatus } from "../components/BackendStatus";
import { DraftBanner } from "../components/DraftBanner";
import { apiBaseUrl } from "../lib/api";

export function HomePage() {
  return (
    <div className="min-h-dvh">
      <DraftBanner />
      <header className="bg-navy-800 text-cream-50">
        <div className="mx-auto flex max-w-5xl items-center gap-3 px-4 py-5">
          <img src="/favicon.svg" alt="" className="h-10 w-10" />
          <div>
            <h1 className="text-2xl font-bold">Karigar Saathi</h1>
            <p className="text-sm text-brass-100">GST registration guidance for Moradabad brass artisans</p>
          </div>
        </div>
      </header>
      <main className="mx-auto flex max-w-5xl flex-col gap-6 px-4 py-8">
        <section aria-labelledby="start" className="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-navy-100">
          <h2 id="start" className="text-xl font-semibold">
            Start a new GST assessment
          </h2>
          <p className="mt-2 text-navy-700">
            The voice assistant arrives in Phase 7. The rules engine is ready and can be tried through the API
            documentation.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              disabled
              className="min-h-12 rounded-xl bg-navy-800 px-5 font-semibold text-cream-50 opacity-60"
            >
              Start new assessment
            </button>
            <a
              href={`${apiBaseUrl}/docs`}
              className="inline-flex min-h-12 items-center rounded-xl border border-navy-800 px-5 font-semibold text-navy-800 hover:bg-navy-100"
            >
              Open API documentation
            </a>
          </div>
        </section>
        <section aria-labelledby="status">
          <h2 id="status" className="mb-3 text-lg font-semibold">
            System status
          </h2>
          <BackendStatus />
        </section>
      </main>
    </div>
  );
}
