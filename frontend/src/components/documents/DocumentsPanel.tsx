import { useRef, useState } from "react";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { ApiError, downloadReadinessPack } from "../../lib/api";
import type { ChecklistItem, ChecklistStatus, DocumentType, DocumentView, SessionView } from "../../lib/types";
import type { Assessment } from "../../hooks/useAssessment";
import { CameraIcon, CheckIcon, DocumentIcon, DownloadIcon } from "../icons";

const STATUS_STYLE: Record<ChecklistStatus, string> = {
  ready: "bg-success-50 text-success-700",
  check: "bg-warning-50 text-warning-700",
  missing: "bg-danger-50 text-danger-700",
  keep_ready: "bg-ink-50 text-ink-800",
  later: "bg-ink-50 text-ink-800",
  optional: "bg-ink-50 text-ink-700",
  not_uploaded: "bg-ink-50 text-ink-700",
};

const DOC_STATUS_STYLE: Record<DocumentView["status"], string> = {
  read: "text-success-700",
  needs_review: "text-warning-700",
  unreadable: "text-danger-700",
};

const ISSUE_STYLE = {
  info: "border-ink-100 text-ink-800",
  warning: "border-warning-700 text-warning-700",
  problem: "border-danger-700 text-danger-700",
} as const;

function errorMessage(error: ApiError, t: ReturnType<typeof useI18n>["t"]): string {
  if (error.status === 413) return t.docs.errors.tooLarge;
  if (error.status === 415) return t.docs.errors.badFormat;
  if (error.status === 503) return t.docs.errors.unavailable;
  if (error.status === 422 && error.message) return error.message;
  return t.docs.errors.failed;
}

function ChecklistRow({
  item,
  disabled,
  onUpload,
}: {
  item: ChecklistItem;
  disabled: boolean;
  onUpload: (type?: DocumentType) => void;
}) {
  const { t } = useI18n();
  const title = t.docs.items[item.id as keyof typeof t.docs.items] ?? item.title;
  const uploadable = item.accepts.length > 0 && item.status !== "ready";
  return (
    <li className="flex items-start gap-3 py-3">
      <span
        className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${
          item.status === "ready" ? "bg-success-700 text-surface" : "bg-surface ring-1 ring-ink-100"
        }`}
        aria-hidden="true"
      >
        {item.status === "ready" ? <CheckIcon className="h-3.5 w-3.5" /> : null}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <p className="font-semibold text-ink-900">{title}</p>
          <span className={`rounded-md px-1.5 py-0.5 text-xs font-semibold ${STATUS_STYLE[item.status]}`}>
            {t.docs.statuses[item.status]}
          </span>
        </div>
        <p lang="en" dir="ltr" className="mt-0.5 text-start text-sm leading-relaxed text-ink-700">
          {item.detail}
        </p>
        {item.citation ? (
          <a
            href={item.citation.source_url}
            target="_blank"
            rel="noreferrer noopener"
            lang="en"
            dir="ltr"
            className="mt-1 inline-block text-xs text-ink-700 underline decoration-brass-300 underline-offset-2 hover:text-ink-900"
          >
            {item.citation.clause}
          </a>
        ) : null}
      </div>
      {uploadable ? (
        <button
          type="button"
          disabled={disabled}
          onClick={() => onUpload(item.accepts.length === 1 ? item.accepts[0] : undefined)}
          className="shrink-0 rounded-lg px-2.5 py-1.5 text-sm font-semibold text-ink-800 ring-1 ring-ink-100 hover:bg-ink-50 disabled:opacity-40"
        >
          {t.docs.uploadFor}
        </button>
      ) : null}
    </li>
  );
}

function DocumentCard({
  document,
  disabled,
  onUse,
  onRemove,
}: {
  document: DocumentView;
  disabled: boolean;
  onUse: () => void;
  onRemove: () => void;
}) {
  const { t } = useI18n();
  const waiting = document.facts.filter((item) => !item.applied);
  const label = t.docs.types[document.document_type] ?? document.label;
  return (
    <article className="rounded-xl bg-paper-50 p-4 ring-1 ring-ink-100">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface text-ink-800 ring-1 ring-ink-100">
            <DocumentIcon />
          </span>
          <div className="min-w-0">
            <p className="font-semibold text-ink-900">{label}</p>
            <p className="truncate text-xs text-ink-700">
              <span className={`font-semibold ${DOC_STATUS_STYLE[document.status]}`}>{t.docs.docStatus[document.status]}</span>
              {document.status !== "unreadable"
                ? ` · ${format(t.docs.confidence, { percent: Math.round(document.read_confidence * 100) })}`
                : ""}
              {document.file_name ? ` · ${document.file_name}` : ""}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onRemove}
          disabled={disabled}
          className="shrink-0 rounded-md px-2 py-1 text-sm text-ink-700 underline decoration-ink-100 underline-offset-4 hover:text-ink-900 disabled:opacity-40"
        >
          {t.docs.remove}
        </button>
      </div>
      {document.fields.length ? (
        <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm" lang="en" dir="ltr">
          {document.fields.map((field) => (
            <div key={field.key} className="contents">
              <dt className="text-start text-ink-700">{field.label}</dt>
              <dd className="break-words text-start font-semibold text-ink-900">{field.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {document.issues.length ? (
        <ul className="mt-3 space-y-1.5" lang="en" dir="ltr">
          {document.issues.map((issue) => (
            <li key={issue.code} className={`border-s-2 ps-2.5 text-start text-sm ${ISSUE_STYLE[issue.severity]}`}>
              {issue.message}
            </li>
          ))}
        </ul>
      ) : null}
      {document.facts.length ? (
        <div className="mt-3 border-t border-ink-100 pt-3">
          <p className="text-sm font-semibold text-ink-800">{t.docs.found}</p>
          <ul className="mt-1.5 flex flex-wrap gap-1.5">
            {document.facts.map((item) => (
              <li
                key={item.fact}
                className={`rounded-md px-2 py-1 text-sm ${item.applied ? "bg-success-50 text-success-700" : "bg-surface text-ink-900 ring-1 ring-ink-100"}`}
              >
                <span className="font-semibold">{t.facts[item.fact]}:</span> {item.display}
                {item.applied ? <CheckIcon className="ms-1 inline h-3.5 w-3.5" /> : null}
              </li>
            ))}
          </ul>
          {waiting.length ? (
            <button
              type="button"
              onClick={onUse}
              disabled={disabled}
              className="mt-3 min-h-10 rounded-lg bg-ink-800 px-4 text-sm font-semibold text-paper-50 hover:bg-ink-900 disabled:opacity-50"
            >
              {t.docs.addAnswers}
            </button>
          ) : (
            <p className="mt-2 text-sm font-semibold text-success-700">{t.docs.added}</p>
          )}
        </div>
      ) : null}
    </article>
  );
}

export function DocumentsPanel({ session, assessment, disabled }: { session: SessionView; assessment: Assessment; disabled: boolean }) {
  const { t } = useI18n();
  const input = useRef<HTMLInputElement>(null);
  const declared = useRef<DocumentType | undefined>(undefined);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const checklist = session.checklist;
  const documents = session.documents ?? [];
  const required = checklist?.items.filter((item) => item.need === "required") ?? [];
  const ready = required.filter((item) => item.status === "ready").length;

  const pick = (type?: DocumentType) => {
    declared.current = type;
    setError(null);
    input.current?.click();
  };

  const onFile = async (file: File | undefined) => {
    if (!file) return;
    setReading(true);
    const result = await assessment.upload(file, declared.current);
    setReading(false);
    if (input.current) input.current.value = "";
    if (result instanceof ApiError) setError(errorMessage(result, t));
  };

  const download = async () => {
    setDownloading(true);
    setError(null);
    try {
      const { blob, fileName } = await downloadReadinessPack(session.id);
      const url = URL.createObjectURL(blob);
      const link = Object.assign(document.createElement("a"), { href: url, download: fileName });
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch {
      setError(t.docs.errors.download);
    } finally {
      setDownloading(false);
    }
  };

  const busy = disabled || reading;
  const contextNote =
    checklist?.context === "not_needed" ? t.docs.contextNotNeeded : checklist?.context === "maybe" ? t.docs.contextMaybe : null;

  return (
    <section aria-labelledby="documents-title" className="rounded-2xl bg-surface ring-1 ring-ink-100">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <h2 id="documents-title" className="text-lg font-bold text-ink-900">
            {t.docs.title}
          </h2>
          <p className="mt-0.5 text-sm text-ink-700">{t.docs.help}</p>
        </div>
        {required.length ? (
          <div className="text-end">
            <p className="text-2xl font-bold tabular-nums leading-none text-ink-900">
              {ready}
              <span className="text-base font-semibold text-ink-700">/{required.length}</span>
            </p>
            <p className="mt-1 text-xs text-ink-700">{t.docs.readyLabel}</p>
          </div>
        ) : null}
      </div>
      {contextNote ? <p className="mx-5 mt-3 rounded-lg bg-ink-50 px-3 py-2 text-sm text-ink-800">{contextNote}</p> : null}

      <div className="px-5 pt-3">
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png,image/webp,application/pdf"
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(event) => void onFile(event.target.files?.[0])}
        />
        <button
          type="button"
          onClick={() => pick()}
          disabled={busy}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-ink-700/40 bg-paper-50 px-4 py-4 font-semibold text-ink-800 transition-colors hover:border-brass-500 hover:bg-brass-50 disabled:opacity-50"
        >
          <CameraIcon />
          {t.docs.upload}
        </button>
        <p className="mt-1.5 text-center text-xs text-ink-700">{t.docs.privacy}</p>
        {reading ? (
          <div role="status" className="mt-3 overflow-hidden rounded-xl bg-paper-50 p-4 ring-1 ring-ink-100">
            <p className="text-sm font-semibold text-ink-800">{t.docs.reading}</p>
            <div className="mt-2 h-1 overflow-hidden rounded-full bg-ink-100">
              <div className="h-full w-1/3 animate-[ks-slide_1.2s_ease-in-out_infinite] rounded-full bg-brass-500" />
            </div>
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="mt-3 rounded-lg border-s-2 border-danger-700 bg-danger-50 px-3 py-2 text-sm text-danger-700">
            {error}
          </p>
        ) : null}
      </div>

      {documents.length ? (
        <div className="mt-4 space-y-3 px-5">
          {[...documents].reverse().map((item) => (
            <DocumentCard
              key={item.id}
              document={item}
              disabled={busy}
              onUse={() => void assessment.addFromDocument(item)}
              onRemove={() => void assessment.dropDocument(item.id)}
            />
          ))}
        </div>
      ) : null}

      {checklist ? (
        <ul className="mt-2 divide-y divide-ink-100 px-5">
          {checklist.items.map((item) => (
            <ChecklistRow key={item.id} item={item} disabled={busy} onUpload={pick} />
          ))}
        </ul>
      ) : null}

      <div className="mt-2 flex flex-wrap items-center justify-between gap-3 rounded-b-2xl border-t border-ink-100 bg-paper-50 px-5 py-4">
        <p className="max-w-sm text-sm text-ink-700">{t.docs.packHelp}</p>
        <button
          type="button"
          onClick={() => void download()}
          disabled={downloading || disabled}
          className="flex min-h-11 items-center gap-2 rounded-xl bg-ink-900 px-4 font-semibold text-paper-50 hover:bg-ink-800 disabled:opacity-50"
        >
          <DownloadIcon />
          {downloading ? t.docs.downloading : t.docs.downloadPack}
        </button>
      </div>
    </section>
  );
}
