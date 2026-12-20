import { Link } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import { BackendStatus } from "../components/BackendStatus";
import { ArrowIcon, BellIcon, CheckIcon, MicIcon, ScaleIcon } from "../components/icons";
import { AppShell } from "../components/layout/AppShell";
import { LANGUAGES } from "../i18n/languages";
import { useI18n } from "../i18n/useI18n";
import { apiBaseUrl } from "../lib/api";

const FEATURE_ICONS = [MicIcon, ScaleIcon, BellIcon];

export function HomePage() {
  const { t, language, setLanguage } = useI18n();
  const { status } = useAuth();
  return (
    <AppShell>
      <main className="flex-1">
        <section className="relative overflow-hidden bg-linear-to-br from-navy-900 via-navy-800 to-navy-700 text-cream-50">
          <div
            aria-hidden="true"
            className="absolute -end-24 -top-24 h-80 w-80 rounded-full bg-brass-500/20 blur-3xl"
          />
          <div
            aria-hidden="true"
            className="absolute -bottom-32 -start-16 h-72 w-72 rounded-full bg-brass-700/20 blur-3xl"
          />
          <div className="relative mx-auto grid max-w-6xl gap-10 px-4 py-14 md:grid-cols-[1.3fr_1fr] md:py-20">
            <div>
              <h1 className="text-4xl font-bold leading-tight sm:text-5xl">{t.home.title}</h1>
              <p className="mt-4 max-w-xl text-lg text-brass-100">{t.home.subtitle}</p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link
                  to="/assess"
                  className="inline-flex min-h-14 items-center gap-2 rounded-2xl bg-brass-500 px-7 text-lg font-bold text-navy-900 shadow-lg transition hover:bg-brass-100"
                >
                  {t.home.start} <ArrowIcon className="h-5 w-5" />
                </Link>
                {status !== "signedIn" ? (
                  <Link
                    to="/signin?mode=register"
                    className="inline-flex min-h-14 items-center gap-2 rounded-2xl border border-cream-50/40 px-6 font-semibold text-cream-50 transition hover:bg-white/10"
                  >
                    <BellIcon className="h-5 w-5" />
                    {t.home.alertsCta}
                  </Link>
                ) : null}
              </div>
            </div>
            <div className="rounded-3xl bg-white/10 p-5 ring-1 ring-white/15 backdrop-blur">
              <p className="text-sm font-semibold uppercase tracking-wider text-brass-100">{t.common.language}</p>
              <div className="mt-3 grid grid-cols-3 gap-2" role="group" aria-label={t.common.language}>
                {LANGUAGES.map((option) => (
                  <button
                    key={option.code}
                    type="button"
                    lang={option.code}
                    dir={option.dir}
                    aria-pressed={option.code === language.code}
                    onClick={() => setLanguage(option.code)}
                    className={`min-h-12 rounded-xl px-2 text-base font-semibold transition ${
                      option.code === language.code
                        ? "bg-brass-500 text-navy-900 shadow"
                        : "bg-white/10 text-cream-50 hover:bg-white/20"
                    }`}
                  >
                    {option.nativeName}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto -mt-8 grid max-w-6xl gap-4 px-4 md:grid-cols-3">
          {t.home.features.map((feature, index) => {
            const Icon = FEATURE_ICONS[index] ?? CheckIcon;
            return (
              <article key={feature.title} className="relative rounded-3xl bg-white p-6 shadow-md ring-1 ring-navy-100">
                <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brass-100 text-brass-700">
                  <Icon />
                </span>
                <h2 className="mt-4 text-lg font-bold text-navy-900">{feature.title}</h2>
                <p className="mt-1 text-navy-700">{feature.body}</p>
              </article>
            );
          })}
        </section>

        <div className="mx-auto grid max-w-6xl gap-6 px-4 py-12 md:grid-cols-2">
          <section aria-labelledby="steps" className="rounded-3xl bg-white p-6 shadow-sm ring-1 ring-navy-100">
            <h2 id="steps" className="text-xl font-bold text-navy-900">
              {t.home.stepsTitle}
            </h2>
            <ol className="mt-5 space-y-4">
              {t.home.steps.map((step, index) => (
                <li key={step} className="flex gap-4">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-navy-800 font-bold text-cream-50">
                    {index + 1}
                  </span>
                  <span className="pt-1.5 text-navy-800">{step}</span>
                </li>
              ))}
            </ol>
          </section>
          <section aria-labelledby="trust" className="rounded-3xl bg-cream-100 p-6 ring-1 ring-brass-500/30">
            <h2 id="trust" className="text-xl font-bold text-navy-900">
              {t.home.trustTitle}
            </h2>
            <ul className="mt-5 space-y-4">
              {t.home.trust.map((point) => (
                <li key={point} className="flex gap-3">
                  <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-success-700 text-white">
                    <CheckIcon className="h-4 w-4" />
                  </span>
                  <span className="text-navy-800">{point}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <section aria-labelledby="status" className="mx-auto max-w-6xl px-4 pb-12">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 id="status" className="text-lg font-semibold text-navy-900">
              {t.home.statusTitle}
            </h2>
            <a href={`${apiBaseUrl}/docs`} className="text-sm font-semibold text-navy-800 underline-offset-2 hover:underline">
              {t.home.apiDocs}
            </a>
          </div>
          <BackendStatus />
        </section>
      </main>
    </AppShell>
  );
}
