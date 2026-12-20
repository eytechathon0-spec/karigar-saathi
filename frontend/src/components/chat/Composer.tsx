import { useCallback, useState, type FormEvent, type KeyboardEvent } from "react";
import { useSpeechRecognition } from "../../hooks/useSpeechRecognition";
import { useI18n } from "../../i18n/useI18n";
import type { InputMode } from "../../lib/types";

interface ComposerProps {
  disabled: boolean;
  onSend: (text: string, mode: InputMode) => void;
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5 rtl:-scale-x-100" fill="currentColor">
      <path d="M3.4 20.4 21 12 3.4 3.6l.1 6.5L15 12l-11.5 1.9z" />
    </svg>
  );
}

export function Composer({ disabled, onSend }: ComposerProps) {
  const { t, language } = useI18n();
  const [text, setText] = useState("");
  const onSpoken = useCallback((spoken: string) => onSend(spoken, "spoken"), [onSend]);
  const mic = useSpeechRecognition(language.speech, onSpoken);
  const listening = mic.state === "listening";

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed, "typed");
    setText("");
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  const micMessage =
    mic.state === "unsupported" ? t.chat.micUnsupported : mic.state === "denied" ? t.chat.micDenied : null;

  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      {listening ? (
        <p aria-live="polite" className="flex items-center gap-2 text-sm font-semibold text-danger-700">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-danger-700" />
          {mic.interim || t.chat.listening}
        </p>
      ) : null}
      <div className="flex items-end gap-2">
        <button
          type="button"
          onClick={listening ? mic.stop : mic.start}
          disabled={disabled || mic.state === "unsupported"}
          aria-pressed={listening}
          aria-label={listening ? t.chat.micStop : t.chat.micStart}
          title={micMessage ?? (listening ? t.chat.micStop : t.chat.micStart)}
          className={`inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-cream-50 shadow transition disabled:cursor-not-allowed disabled:opacity-40 ${
            listening ? "bg-danger-700 ring-4 ring-danger-700/25" : "bg-brass-700 hover:bg-brass-500"
          }`}
        >
          <MicIcon />
        </button>
        <label htmlFor="composer" className="sr-only">
          {t.chat.placeholder}
        </label>
        <textarea
          id="composer"
          rows={2}
          value={text}
          disabled={disabled}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          maxLength={1000}
          placeholder={t.chat.placeholder}
          className="min-h-12 flex-1 resize-none rounded-2xl border border-navy-700/30 bg-white px-4 py-2.5 text-base text-navy-900 placeholder:text-navy-700/50 focus:border-navy-700 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={disabled || !text.trim()}
          aria-label={t.chat.send}
          className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-navy-800 text-cream-50 shadow transition hover:bg-navy-700 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <SendIcon />
        </button>
      </div>
      <p className="text-xs text-navy-700">{micMessage ?? t.chat.languageHint}</p>
    </form>
  );
}
