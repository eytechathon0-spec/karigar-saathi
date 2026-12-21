import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSpeechRecognition } from "../../hooks/useSpeechRecognition";
import { useVoiceRecorder } from "../../hooks/useVoiceRecorder";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import {
  downloadApplication,
  fetchApplication,
  heardApplicationField,
  saveApplication,
  speakApplicationField,
} from "../../lib/api";
import type {
  ApplicationField,
  ApplicationValue,
  ApplicationView,
  SessionView,
  SpeechStatus,
  SpokenFieldValue,
} from "../../lib/types";
import { CheckIcon, DownloadIcon } from "../icons";

interface ApplicationPanelProps {
  session: SessionView;
  states: string[];
  disabled: boolean;
  serverVoice: SpeechStatus | null;
}

const SPEAKABLE = new Set([
  "text",
  "name",
  "pan",
  "email",
  "mobile",
  "landline",
  "pin",
  "date",
  "birth_date",
  "aadhaar_last4",
  "account_last4",
  "ifsc",
  "hsn",
  "hsn_list",
  "sac",
]);

const ORIGIN_STYLE: Record<string, string> = {
  conversation: "bg-ink-50 text-ink-800",
  document: "bg-ink-50 text-ink-800",
  earlier_answer: "bg-ink-50 text-ink-700",
  suggested: "bg-warning-50 text-warning-700",
  you: "bg-success-50 text-success-700",
  spoken: "bg-success-50 text-success-700",
  derived: "bg-ink-50 text-ink-700",
  rulebook: "bg-ink-50 text-ink-700",
};

const INPUT_HINTS: Partial<Record<ApplicationField["kind"], { inputMode: "text" | "email" | "tel" | "numeric"; maxLength?: number }>> = {
  pan: { inputMode: "text", maxLength: 12 },
  email: { inputMode: "email", maxLength: 120 },
  mobile: { inputMode: "tel", maxLength: 16 },
  landline: { inputMode: "tel", maxLength: 16 },
  pin: { inputMode: "numeric", maxLength: 7 },
  aadhaar_last4: { inputMode: "numeric", maxLength: 14 },
  account_last4: { inputMode: "numeric", maxLength: 20 },
  ifsc: { inputMode: "text", maxLength: 12 },
  hsn: { inputMode: "numeric", maxLength: 8 },
  sac: { inputMode: "numeric", maxLength: 6 },
};

function lookup(map: object, key: string | null | undefined): string | undefined {
  if (!key) return undefined;
  return (map as Record<string, string>)[key];
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
    </svg>
  );
}

function sameValue(a: ApplicationValue, b: ApplicationValue): boolean {
  if (Array.isArray(a) || Array.isArray(b)) {
    return JSON.stringify(a ?? []) === JSON.stringify(b ?? []);
  }
  return (a ?? "") === (b ?? "");
}

export function ApplicationPanel({ session, states, disabled, serverVoice }: ApplicationPanelProps) {
  const { t, language } = useI18n();
  const a = t.application;
  const [view, setView] = useState<ApplicationView | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [active, setActive] = useState(0);
  const [drafts, setDrafts] = useState<Record<string, ApplicationValue>>({});
  const [spoken, setSpoken] = useState<Set<string>>(new Set());
  const [errors, setErrors] = useState<Record<string, { code: string; message: string; suggestion?: string | null }>>({});
  const [changing, setChanging] = useState<Set<string>>(new Set());
  const [heard, setHeard] = useState<{ field: string; text: string } | null>(null);
  const [listening, setListening] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState(false);
  const listeningRef = useRef<string | null>(null);
  const panelRef = useRef<HTMLElement | null>(null);
  const positionedRef = useRef(false);

  const load = useCallback(() => {
    const controller = new AbortController();
    setLoadError(false);
    fetchApplication(session.id, controller.signal)
      .then(setView)
      .catch(() => {
        if (!controller.signal.aborted) setLoadError(true);
      });
    return controller;
  }, [session.id]);

  useEffect(() => {
    const controller = load();
    return () => controller.abort();
  }, [load, session.application_available, session.updated_at]);

  useEffect(() => {
    if (!view?.available || positionedRef.current) return;
    positionedRef.current = true;
    const first = view.sections.findIndex((item) => !item.complete);
    setActive(first === -1 ? 0 : first);
  }, [view]);

  const applySpoken = useCallback((result: SpokenFieldValue) => {
    setHeard({ field: result.field, text: result.transcript });
    if (result.value !== null && result.value !== undefined) {
      setDrafts((current) => ({ ...current, [result.field]: result.value }));
      setSpoken((current) => new Set(current).add(result.field));
      setChanging((current) => new Set(current).add(result.field));
    }
    setErrors((current) => {
      const next = { ...current };
      if (result.error) next[result.field] = { code: result.error.code, message: result.error.message };
      else delete next[result.field];
      return next;
    });
  }, []);

  const failVoice = useCallback((field: string) => {
    setErrors((current) => ({ ...current, [field]: { code: "voice", message: a.voiceFailed } }));
  }, [a.voiceFailed]);

  const onRecorded = useCallback(
    (audio: Blob) => {
      const field = listeningRef.current;
      setListening(null);
      listeningRef.current = null;
      if (!field) return;
      speakApplicationField(session.id, field, audio, language.code)
        .then(applySpoken)
        .catch(() => failVoice(field));
    },
    [session.id, language.code, applySpoken, failVoice],
  );

  const onBrowserHeard = useCallback(
    (text: string) => {
      const field = listeningRef.current;
      setListening(null);
      listeningRef.current = null;
      if (!field || !text.trim()) return;
      heardApplicationField(session.id, field, text)
        .then(applySpoken)
        .catch(() => failVoice(field));
    },
    [session.id, applySpoken, failVoice],
  );

  const useServer = serverVoice?.available === true;
  const recorder = useVoiceRecorder(serverVoice?.max_seconds ?? 30, onRecorded);
  const browser = useSpeechRecognition(language.speech, onBrowserHeard);
  const voiceSupported = useServer ? recorder.state !== "unsupported" : browser.state !== "unsupported";

  useEffect(() => {
    if (useServer && listening && recorder.state === "idle" && recorder.notice === "no_speech") {
      failVoice(listening);
      setListening(null);
      listeningRef.current = null;
    }
  }, [useServer, listening, recorder.state, recorder.notice, failVoice]);

  const toggleVoice = (field: string) => {
    if (listening === field) {
      if (useServer) recorder.stop();
      else browser.stop();
      return;
    }
    if (listening) return;
    setHeard(null);
    listeningRef.current = field;
    setListening(field);
    if (useServer) void recorder.start();
    else browser.start();
  };

  const sections = view?.sections ?? [];
  const section = sections[Math.min(active, Math.max(sections.length - 1, 0))];

  const pendingValues = useMemo(() => {
    if (!section) return {};
    const values: Record<string, ApplicationValue> = {};
    for (const field of section.fields) {
      if (!(field.id in drafts)) continue;
      const draft = drafts[field.id];
      if (field.sensitive ? draft !== "" && draft !== null : !sameValue(draft, field.value)) {
        values[field.id] = draft;
      }
    }
    return values;
  }, [drafts, section]);

  const save = async (advance: boolean) => {
    if (!section) return;
    const values = pendingValues;
    setSaving(true);
    try {
      if (Object.keys(values).length) {
        const result = await saveApplication(
          session.id,
          values,
          Object.keys(values).filter((id) => spoken.has(id)),
        );
        setView(result.application);
        const failed = new Set(result.errors.map((item) => item.field));
        setErrors((current) => {
          const next = { ...current };
          for (const id of Object.keys(values)) delete next[id];
          for (const item of result.errors) {
            next[item.field] = { code: item.code, message: item.message, suggestion: item.suggestion };
          }
          return next;
        });
        setDrafts((current) => {
          const next = { ...current };
          for (const id of Object.keys(values)) if (!failed.has(id)) delete next[id];
          return next;
        });
        setChanging((current) => new Set([...current].filter((id) => failed.has(id))));
        if (failed.size) {
          const first = section.fields.find((item) => failed.has(item.id));
          if (first) window.setTimeout(() => document.getElementById(`app-${first.id}`)?.focus(), 60);
          return;
        }
        setSavedAt(Date.now());
      }
      setHeard(null);
      if (advance && active < sections.length - 1) {
        setActive(active + 1);
        panelRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    } catch {
      setLoadError(true);
    } finally {
      setSaving(false);
    }
  };

  const download = async () => {
    setDownloading(true);
    setDownloadError(false);
    try {
      const { blob, fileName } = await downloadApplication(session.id);
      const url = URL.createObjectURL(blob);
      const link = Object.assign(document.createElement("a"), { href: url, download: fileName });
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch {
      setDownloadError(true);
    } finally {
      setDownloading(false);
    }
  };

  if (!session.application_available || (view && !view.available)) {
    const reason = view?.availability ?? "incomplete";
    return (
      <section id="application" className="rounded-2xl bg-surface p-5 ring-1 ring-ink-100">
        <h2 className="text-lg font-bold text-ink-900">{a.title}</h2>
        <p className="mt-1 text-ink-700">{lookup(a.locked, reason) ?? a.locked.incomplete}</p>
      </section>
    );
  }

  if (!view) {
    return (
      <section id="application" className="rounded-2xl bg-surface p-5 ring-1 ring-ink-100">
        <h2 className="text-lg font-bold text-ink-900">{a.title}</h2>
        {loadError ? (
          <button type="button" onClick={() => load()} className="mt-2 font-semibold text-danger-700 underline">
            {a.loadError}
          </button>
        ) : (
          <p className="mt-1 text-ink-700">{t.common.loading}</p>
        )}
      </section>
    );
  }

  const percent = view.required_total ? Math.round((view.required_filled / view.required_total) * 100) : 0;
  const missingCount = view.required_total - view.required_filled;

  const valueOf = (field: ApplicationField): ApplicationValue => {
    if (field.id in drafts) return drafts[field.id];
    return field.sensitive ? "" : field.value;
  };
  const setValue = (field: ApplicationField, value: ApplicationValue) => {
    setDrafts((current) => ({ ...current, [field.id]: value }));
    setSpoken((current) => {
      const next = new Set(current);
      next.delete(field.id);
      return next;
    });
  };

  const renderInput = (field: ApplicationField) => {
    const label = lookup(a.fields, field.id) ?? field.label;
    const inputId = `app-${field.id}`;
    const value = valueOf(field);
    const locked = disabled || saving;
    if (field.state === "fixed") {
      const fixed = lookup(a.fixed, field.id) ?? (field.kind === "option" ? a.no : field.display) ?? "–";
      return <p className="mt-1 font-semibold text-ink-900">{fixed}</p>;
    }
    if (field.kind === "yesno" || field.kind === "option") {
      return (
        <div className="mt-1.5 flex gap-2" role="radiogroup" aria-label={label}>
          {(["yes", "no"] as const).map((option) => (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={value === option}
              disabled={locked}
              onClick={() => setValue(field, option)}
              className={`min-h-10 min-w-20 rounded-lg px-4 font-semibold ring-1 ${
                value === option ? "bg-ink-900 text-paper-50 ring-ink-900" : "bg-surface text-ink-800 ring-ink-100 hover:bg-ink-50"
              }`}
            >
              {option === "yes" ? a.yes : a.no}
            </button>
          ))}
        </div>
      );
    }
    if (field.kind === "multi") {
      const picked = Array.isArray(value) ? value : [];
      return (
        <div className="mt-1.5 flex flex-wrap gap-2" role="group" aria-label={label}>
          {field.options.map((option) => {
            const on = picked.includes(option.value);
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={on}
                disabled={locked}
                onClick={() =>
                  setValue(field, on ? picked.filter((item) => item !== option.value) : [...picked, option.value])
                }
                className={`min-h-9 rounded-full px-3.5 text-sm font-semibold ring-1 ${
                  on ? "bg-brass-300 text-ink-900 ring-brass-500" : "bg-surface text-ink-800 ring-ink-100 hover:bg-ink-50"
                }`}
              >
                {lookup(a.options, option.value) ?? option.label}
              </button>
            );
          })}
        </div>
      );
    }
    if (field.kind === "choice" && field.options.length <= 3) {
      return (
        <div className="mt-1.5 flex flex-wrap gap-2" role="radiogroup" aria-label={label}>
          {field.options.map((option) => (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={value === option.value}
              disabled={locked}
              onClick={() => setValue(field, option.value)}
              className={`min-h-10 rounded-lg px-4 font-semibold ring-1 ${
                value === option.value ? "bg-ink-900 text-paper-50 ring-ink-900" : "bg-surface text-ink-800 ring-ink-100 hover:bg-ink-50"
              }`}
            >
              {lookup(a.options, option.value) ?? option.label}
            </button>
          ))}
        </div>
      );
    }
    if (field.kind === "choice" || field.kind === "state") {
      const choices =
        field.kind === "state"
          ? states.map((state) => ({ value: state, label: state }))
          : field.options.map((option) => ({ value: option.value, label: lookup(a.options, option.value) ?? option.label }));
      return (
        <select
          id={inputId}
          value={typeof value === "string" ? value : ""}
          disabled={locked}
          onChange={(event) => setValue(field, event.target.value || null)}
          className="mt-1.5 min-h-11 w-full rounded-xl bg-surface px-3 text-ink-900 ring-1 ring-ink-100 focus:ring-2 focus:ring-brass-500"
        >
          <option value="">{a.choose}</option>
          {choices.map((choice) => (
            <option key={choice.value} value={choice.value}>
              {choice.label}
            </option>
          ))}
        </select>
      );
    }
    const isDate = field.kind === "date" || field.kind === "birth_date";
    const hints = INPUT_HINTS[field.kind];
    const text = Array.isArray(value) ? value.join(", ") : (value ?? "");
    const showMasked = field.sensitive && field.state === "filled" && !changing.has(field.id);
    if (showMasked) {
      return (
        <div className="mt-1.5 flex items-center gap-3">
          <span className="font-mono font-semibold tracking-wider text-ink-900" dir="ltr">
            {field.display}
          </span>
          <button
            type="button"
            disabled={locked}
            onClick={() => setChanging((current) => new Set(current).add(field.id))}
            className="text-sm font-semibold text-ink-800 underline decoration-ink-100 underline-offset-4 hover:decoration-brass-500"
          >
            {a.change}
          </button>
        </div>
      );
    }
    const canSpeak = voiceSupported && SPEAKABLE.has(field.kind);
    const isListening = listening === field.id;
    return (
      <div className="mt-1.5 flex items-center gap-2">
        <input
          id={inputId}
          type={isDate ? "date" : field.kind === "email" ? "email" : "text"}
          dir="ltr"
          value={text}
          disabled={locked}
          inputMode={hints?.inputMode}
          maxLength={hints?.maxLength ?? 160}
          autoComplete="off"
          autoCapitalize={field.kind === "pan" || field.kind === "ifsc" ? "characters" : field.kind === "name" ? "words" : "off"}
          spellCheck={false}
          aria-invalid={Boolean(errors[field.id])}
          aria-describedby={errors[field.id] ? `${inputId}-error` : undefined}
          onChange={(event) => setValue(field, event.target.value)}
          className="min-h-11 min-w-0 flex-1 rounded-xl bg-surface px-3 text-ink-900 ring-1 ring-ink-100 placeholder:text-ink-700/60 focus:ring-2 focus:ring-brass-500 aria-invalid:ring-2 aria-invalid:ring-danger-700"
        />
        {canSpeak ? (
          <button
            type="button"
            onClick={() => toggleVoice(field.id)}
            disabled={locked || (listening !== null && !isListening)}
            aria-pressed={isListening}
            aria-label={isListening ? a.stopSpeaking : a.speak}
            title={isListening ? a.stopSpeaking : a.speak}
            className={`keep-dark inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full ring-1 ring-brass-300/30 disabled:opacity-40 ${
              isListening ? "anim-ring bg-danger-700 text-surface" : "bg-ink-900 text-brass-300 hover:bg-ink-800"
            }`}
          >
            <MicIcon />
          </button>
        ) : null}
      </div>
    );
  };

  const noteFor = (field: ApplicationField): string | undefined => {
    if (field.kind === "option") return field.state === "fixed" ? a.notes.option_closed : a.notes.option_open;
    return lookup(a.notes, field.id) ?? (language.code === "en" ? (field.note ?? undefined) : undefined);
  };

  const lastSection = active >= sections.length - 1;

  return (
    <section id="application" ref={panelRef} aria-labelledby="application-title" className="scroll-mt-20 rounded-2xl bg-surface ring-1 ring-ink-100">
      <div className="border-b border-ink-100 px-5 pb-4 pt-5">
        <h2 id="application-title" className="text-lg font-bold text-ink-900">
          {a.title}
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-ink-700">{a.intro}</p>
        <div className="mt-3 flex items-center gap-3">
          <div
            className="h-2 flex-1 overflow-hidden rounded-full bg-ink-50"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
            aria-label={format(a.progress, { filled: view.required_filled, total: view.required_total })}
          >
            <div className="h-full rounded-full bg-success-700 transition-all duration-500" style={{ width: `${percent}%` }} />
          </div>
          <span className="shrink-0 text-xs font-semibold text-ink-700">
            {view.complete ? a.complete : format(a.progress, { filled: view.required_filled, total: view.required_total })}
          </span>
        </div>
        <nav className="-mx-1 mt-3 flex gap-1.5 overflow-x-auto px-1 pb-1" aria-label={a.title}>
          {sections.map((item, index) => (
            <button
              key={item.id}
              type="button"
              aria-current={index === active ? "step" : undefined}
              onClick={() => setActive(index)}
              className={`inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-full px-3 text-sm font-semibold ring-1 ${
                index === active
                  ? "bg-ink-900 text-paper-50 ring-ink-900"
                  : item.complete && item.required_total
                    ? "bg-success-50 text-success-700 ring-success-700/30"
                    : "bg-surface text-ink-800 ring-ink-100 hover:bg-ink-50"
              }`}
            >
              {item.complete && item.required_total ? <CheckIcon className="h-3.5 w-3.5" /> : <span className="text-xs opacity-70">{index + 1}</span>}
              {lookup(a.sections, item.id) ?? item.title}
            </button>
          ))}
        </nav>
      </div>

      {section ? (
        <div key={section.id} className="anim-from-end px-5 py-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-base font-bold text-ink-900">{lookup(a.sections, section.id) ?? section.title}</h3>
            <span className="text-xs text-ink-700" lang="en" dir="ltr">
              {section.form_ref}
            </span>
          </div>
          <ul className="mt-2 divide-y divide-ink-100">
            {section.fields.map((field) => {
              const label = lookup(a.fields, field.id) ?? field.label;
              const error = errors[field.id];
              const note = noteFor(field);
              const origin = field.id in drafts ? null : field.origin;
              return (
                <li key={field.id} className="py-3">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <label htmlFor={`app-${field.id}`} className="font-semibold text-ink-900">
                      {label}
                    </label>
                    {field.required ? (
                      <span className="rounded-full bg-danger-50 px-2 py-0.5 text-[11px] font-bold text-danger-700">{a.required}</span>
                    ) : field.state !== "fixed" ? (
                      <span className="rounded-full bg-ink-50 px-2 py-0.5 text-[11px] font-semibold text-ink-700">{a.optional}</span>
                    ) : null}
                    {origin && field.state !== "fixed" ? (
                      <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${ORIGIN_STYLE[origin] ?? ""}`}>
                        {lookup(a.origin, origin)}
                      </span>
                    ) : null}
                  </div>
                  {renderInput(field)}
                  {note ? <p className="mt-1 text-sm text-ink-700">{note}</p> : null}
                  {heard?.field === field.id && !error ? (
                    <p className="mt-1 text-sm text-success-700" aria-live="polite">
                      {format(a.heard, { text: heard.text })}
                    </p>
                  ) : null}
                  {listening === field.id ? (
                    <p className="mt-1 text-sm font-semibold text-danger-700" aria-live="polite">
                      {a.listening}
                    </p>
                  ) : null}
                  {error ? (
                    <p id={`app-${field.id}-error`} role="alert" className="mt-1 text-sm font-semibold text-danger-700">
                      {error.code === "voice" ? error.message : (lookup(a.errors, error.code) ?? error.message)}
                    </p>
                  ) : null}
                  {error?.suggestion ? (
                    <button
                      type="button"
                      onClick={() => {
                        setValue(field, error.suggestion ?? null);
                        setErrors((current) => {
                          const next = { ...current };
                          delete next[field.id];
                          return next;
                        });
                      }}
                      className="mt-1.5 inline-flex min-h-9 items-center rounded-full bg-brass-50 px-3.5 text-sm font-semibold text-brass-900 ring-1 ring-brass-500/40 hover:bg-brass-100"
                    >
                      {format(a.useSuggestion, { text: error.suggestion })}
                    </button>
                  ) : null}
                  {field.problem ? (
                    <p role="alert" className="mt-1 text-sm font-semibold text-warning-700">
                      {lookup(a.problems, field.problem)}
                    </p>
                  ) : null}
                </li>
              );
            })}
          </ul>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {active > 0 ? (
              <button
                type="button"
                onClick={() => setActive(active - 1)}
                disabled={saving}
                className="min-h-11 rounded-xl px-4 font-semibold text-ink-800 ring-1 ring-ink-100 hover:bg-ink-50"
              >
                {a.back}
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => void save(!lastSection)}
              disabled={saving || disabled}
              className="min-h-11 rounded-xl bg-ink-900 px-5 font-semibold text-paper-50 hover:bg-ink-800 disabled:opacity-50"
            >
              {saving ? a.saving : lastSection ? a.finish : a.saveNext}
            </button>
            {section.optional && !lastSection && !Object.keys(pendingValues).length ? (
              <button
                type="button"
                onClick={() => setActive(active + 1)}
                className="min-h-11 rounded-xl px-4 font-semibold text-ink-800 hover:bg-ink-50"
              >
                {a.skip}
              </button>
            ) : null}
            {savedAt && !saving ? (
              <span key={savedAt} className="anim-pop inline-flex items-center gap-1 text-sm font-semibold text-success-700" aria-live="polite">
                <CheckIcon className="h-4 w-4" />
                {a.saved}
              </span>
            ) : null}
          </div>
        </div>
      ) : null}

      <div className="border-t border-ink-100 px-5 py-4">
        <button
          type="button"
          onClick={() => void download()}
          disabled={downloading}
          className={`inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl px-5 font-bold disabled:opacity-60 ${
            view.complete ? "bg-brass-300 text-ink-900 hover:bg-brass-100" : "bg-surface text-ink-900 ring-1 ring-brass-500 hover:bg-brass-50"
          }`}
        >
          <DownloadIcon className="h-5 w-5" />
          {downloading ? t.docs.downloading : view.complete ? a.download : format(a.downloadMissing, { count: missingCount })}
        </button>
        {downloadError ? <p className="mt-2 text-sm font-semibold text-danger-700">{a.downloadError}</p> : null}
        <p className="mt-2 text-xs leading-relaxed text-ink-700">{a.draftNotice}</p>
      </div>
    </section>
  );
}
