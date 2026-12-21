import { Link } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import { BackendStatus } from "../components/BackendStatus";
import { ArrowIcon, BellIcon, CheckIcon, DocumentIcon, MicIcon, ScaleIcon } from "../components/icons";
import { AppShell } from "../components/layout/AppShell";
import { LANGUAGES } from "../i18n/languages";
import { useI18n } from "../i18n/useI18n";
import { apiBaseUrl } from "../lib/api";

const FEATURE_ICONS = [MicIcon, ScaleIcon, DocumentIcon];

function ExamplePlate() {
  const { t } = useI18n();
  const example = t.demo.scenarios.handicraft;
  return (
    <figure className="plate anim-float w-full max-w-md rounded-[22px] px-7 pb-5 pt-7 md:rotate-[-1.5deg]">
      <span className="plate-sheen" aria-hidden="true" />
      <div className="relative flex items-start justify-between gap-3">
        <p className="engraved text-sm font-semibold text-brass-900/80">{t.decision.title}</p>
        <span className="rounded-full bg-white/45 px-2.5 py-0.5 text-xs font-bold text-brass-900 ring-1 ring-brass-900/25">
          {t.demo.label}
        </span>
      </div>
      <p className="engraved relative mt-3 text-[1.85rem] font-bold leading-[1.12] tracking-[-0.01em] text-brass-900">
        {t.decision.pathways.HANDICRAFT_EXEMPTION}
      </p>
      <figcaption className="engraved relative mt-2 text-[0.95rem] text-brass-900/85">
        {example.title}. {example.summary}.
      </figcaption>
      <div className="plate-rule relative mt-6" aria-hidden="true" />
      <p className="engraved relative mt-2 text-xs text-brass-900/80" lang="en" dir="ltr">
        Notification 56/2018-Central Tax · Para 1(i)
      </p>
    </figure>
  );
}

export function HomePage() {
  const { t, language, setLanguage } = useI18n();
  const { status } = useAuth();
  return (
    <AppShell>
      <main className="flex-1">
        <section className="keep-dark bg-ink-900 text-paper-50">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-16 pt-12 sm:px-6 md:grid-cols-[1.15fr_1fr] md:pb-24 md:pt-20">
            <div>
              <h1 data-reveal="start" data-step="1" className="max-w-[14ch] text-[2.6rem] font-bold leading-[1.05] tracking-[-0.02em] sm:text-[3.5rem]">
                {t.home.title}
              </h1>
              <p data-reveal="start" data-step="2" className="mt-5 max-w-[46ch] text-lg leading-relaxed text-ink-100/85">{t.home.subtitle}</p>
              <div data-reveal="start" data-step="3" className="mt-9 flex flex-wrap gap-3">
                <Link
                  to="/assess"
                  className="inline-flex min-h-14 items-center gap-2 rounded-xl bg-brass-300 px-7 text-lg font-bold text-ink-900 transition-colors hover:bg-brass-100"
                >
                  {t.home.start} <ArrowIcon className="h-5 w-5 rtl:-scale-x-100" />
                </Link>
                {status !== "signedIn" ? (
                  <Link
                    to="/signin?mode=register"
                    className="inline-flex min-h-14 items-center gap-2 rounded-xl px-5 font-semibold text-paper-50 ring-1 ring-paper-50/30 transition-colors hover:bg-white/5"
                  >
                    <BellIcon className="h-5 w-5" />
                    {t.home.alertsCta}
                  </Link>
                ) : null}
              </div>
            </div>
            <div data-reveal="end" data-step="3" className="flex justify-center md:justify-end">
              <ExamplePlate />
            </div>
          </div>
          <div className="border-t border-white/10">
            <div
              className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-1 gap-y-2 px-4 py-4 sm:px-6"
              role="group"
              aria-label={t.common.language}
            >
              <span className="me-3 text-sm text-ink-100/70">{t.common.language}</span>
              {LANGUAGES.map((option) => (
                <button
                  key={option.code}
                  type="button"
                  lang={option.code}
                  dir={option.dir}
                  aria-pressed={option.code === language.code}
                  onClick={() => setLanguage(option.code)}
                  className={`min-h-10 rounded-lg px-3 text-[0.95rem] font-semibold transition-colors ${
                    option.code === language.code ? "bg-paper-50 text-ink-900" : "text-ink-100/85 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  {option.nativeName}
                </button>
              ))}
            </div>
          </div>
        </section>

        <section className="mx-auto grid max-w-6xl gap-y-8 px-4 py-14 sm:px-6 md:grid-cols-3 md:divide-x md:divide-ink-100 rtl:md:divide-x-reverse">
          {t.home.features.map((feature, index) => {
            const Icon = FEATURE_ICONS[index] ?? CheckIcon;
            return (
              <article key={feature.title} data-reveal="" data-step={String(index + 1)} className="lift rounded-xl py-2 md:px-8 md:first:ps-0 md:last:pe-0">
                <Icon className="h-6 w-6 text-brass-700" />
                <h2 className="mt-3 text-lg font-bold text-ink-900">{feature.title}</h2>
                <p className="mt-1.5 leading-relaxed text-ink-700">{feature.body}</p>
              </article>
            );
          })}
        </section>

        <div className="border-y border-ink-100 bg-surface">
          <div className="mx-auto grid max-w-6xl gap-12 px-4 py-14 sm:px-6 md:grid-cols-[1.2fr_1fr]">
            <section aria-labelledby="steps" data-reveal="start">
              <h2 id="steps" className="text-2xl font-bold tracking-[-0.01em] text-ink-900">
                {t.home.stepsTitle}
              </h2>
              <ol className="mt-6 space-y-5">
                {t.home.steps.map((step, index) => (
                  <li key={step} data-reveal="start" data-step={String(index + 1)} className="flex gap-4">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-brass-500 text-sm font-bold text-brass-700">
                      {index + 1}
                    </span>
                    <span className="pt-1 leading-relaxed text-ink-800">{step}</span>
                  </li>
                ))}
              </ol>
            </section>
            <section aria-labelledby="trust" data-reveal="end" data-step="2" className="md:border-s md:border-ink-100 md:ps-12">
              <h2 id="trust" className="text-2xl font-bold tracking-[-0.01em] text-ink-900">
                {t.home.trustTitle}
              </h2>
              <ul className="mt-6 space-y-4">
                {t.home.trust.map((point, trustIndex) => (
                  <li key={point} data-reveal="end" data-step={String(Math.min(trustIndex + 2, 8))} className="flex gap-3">
                    <CheckIcon className="mt-1 h-5 w-5 shrink-0 text-success-700" />
                    <span className="leading-relaxed text-ink-800">{point}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </div>

        <section aria-labelledby="status" data-reveal="" className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 id="status" className="text-base font-semibold text-ink-900">
              {t.home.statusTitle}
            </h2>
            <a href={`${apiBaseUrl}/docs`} className="text-sm font-semibold text-ink-800 underline decoration-ink-100 underline-offset-4 hover:decoration-brass-500">
              {t.home.apiDocs}
            </a>
          </div>
          <BackendStatus />
        </section>
      </main>
    </AppShell>
  );
}
