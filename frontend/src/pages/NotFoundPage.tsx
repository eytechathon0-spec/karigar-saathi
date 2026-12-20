import { Link } from "react-router-dom";
import { useI18n } from "../i18n/useI18n";

export function NotFoundPage() {
  const { t } = useI18n();
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-3xl font-bold text-ink-900">{t.notFound.title}</h1>
      <Link to="/" className="rounded-xl bg-ink-800 px-5 py-3 font-semibold text-paper-50">
        {t.notFound.back}
      </Link>
    </main>
  );
}
