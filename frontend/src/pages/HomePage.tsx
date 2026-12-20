import { Link } from "react-router-dom";
import { BackendStatus } from "../components/BackendStatus";
import { DraftBanner } from "../components/DraftBanner";
import { AppHeader } from "../components/layout/AppHeader";
import { LANGUAGES } from "../i18n/languages";
import { useI18n } from "../i18n/useI18n";
import { apiBaseUrl } from "../lib/api";

export function HomePage() {
  const { t, language, setLanguage } = useI18n();
  return (
    <div className="min-h-dvh">
      <DraftBanner />
      <AppHeader />
      <main className="mx-auto flex max-w-5xl flex-col gap-8 px-4 py-8">
        <section className="rounded-3xl bg-white p-6 shadow-sm ring-1 ring-navy-100 sm:p-8">
          <h1 className="text-3xl font-bold leading-tight text-navy-900 sm:text-4xl">{t.home.title}</h1>
          <p className="mt-3 max-w-2xl text-lg text-navy-700">{t.home.subtitle}</p>
          <div className="mt-5 flex flex-wrap gap-2" role="group" aria-label={t.common.language}>
            {LANGUAGES.map((option) => (
              <button
                key={option.code}
                type="button"
                lang={option.code}
                dir={option.dir}
                aria-pressed={option.code === language.code}
                onClick={() => setLanguage(option.code)}
                className={`min-h-11 rounded-full px-4 text-base font-semibold ring-1 transition ${
                  option.code === language.code
                    ? "bg-navy-800 text-cream-50 ring-navy-800"
                    : "bg-cream-50 text-navy-800 ring-navy-700/30 hover:bg-navy-50"
                }`}
              >
                {option.nativeName}
              </button>
            ))}
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link
              to="/assess"
              className="inline-flex min-h-14 items-center rounded-2xl bg-brass-700 px-7 text-lg font-bold text-white shadow-md transition hover:bg-brass-500"
            >
              {t.home.start}
            </Link>
            <a
              href={`${apiBaseUrl}/docs`}
              className="inline-flex min-h-14 items-center rounded-2xl border border-navy-800 px-5 font-semibold text-navy-800 hover:bg-navy-50"
            >
              {t.home.apiDocs}
            </a>
          </div>
        </section>
        <div className="grid gap-6 md:grid-cols-2">
          <section aria-labelledby="steps" className="rounded-3xl bg-white p-6 shadow-sm ring-1 ring-navy-100">
            <h2 id="steps" className="text-xl font-bold text-navy-900">
              {t.home.stepsTitle}
            </h2>
            <ol className="mt-4 space-y-3">
              {t.home.steps.map((step, index) => (
                <li key={step} className="flex gap-3">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-navy-800 font-bold text-cream-50">
                    {index + 1}
                  </span>
                  <span className="pt-1 text-navy-800">{step}</span>
                </li>
              ))}
            </ol>
          </section>
          <section aria-labelledby="trust" className="rounded-3xl bg-navy-800 p-6 text-cream-50 shadow-sm">
            <h2 id="trust" className="text-xl font-bold">
              {t.home.trustTitle}
            </h2>
            <ul className="mt-4 space-y-3">
              {t.home.trust.map((point) => (
                <li key={point} className="flex gap-3">
                  <svg viewBox="0 0 24 24" aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-brass-500" fill="none" stroke="currentColor" strokeWidth="3">
                    <path d="m5 12 5 5L20 7" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
        <section aria-labelledby="status">
          <h2 id="status" className="mb-3 text-lg font-semibold text-navy-900">
            {t.home.statusTitle}
          </h2>
          <BackendStatus />
        </section>
      </main>
    </div>
  );
}
