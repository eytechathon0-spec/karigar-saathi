import { useCallback, useState, type FormEvent, type KeyboardEvent } from "react";
import { useSpeechRecognition } from "../../hooks/useSpeechRecognition";
import { useVoiceRecorder } from "../../hooks/useVoiceRecorder";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import type { InputMode, SpeechStatus } from "../../lib/types";

interface ComposerProps {
  disabled: boolean;
  transcribing: boolean;
  llmAvailable: boolean;
  serverVoice: SpeechStatus | null;
  onSend: (text: string, mode: InputMode) => void;
  onVoice: (audio: Blob) => void;
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" strokeLinecap="round" />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-5 w-5" fill="currentColor">
      <rect x="6" y="6" width="12" height="12" rx="2" />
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

export function Composer({ disabled, transcribing, llmAvailable, serverVoice, onSend, onVoice }: ComposerProps) {
  const { t, language } = useI18n();
  const [text, setText] = useState("");
  const useServer = serverVoice?.available === true;
  const maxSeconds = serverVoice?.max_seconds ?? 30;
  const onSpoken = useCallback((spoken: string) => onSend(spoken, "spoken"), [onSend]);
  const browser = useSpeechRecognition(language.speech, onSpoken);
  const recorder = useVoiceRecorder(maxSeconds, onVoice);

  const listening = useServer ? recorder.state === "recording" : browser.state === "listening";
  const unsupported = useServer ? recorder.state === "unsupported" : browser.state === "unsupported";
  const denied = useServer ? recorder.state === "denied" : browser.state === "denied";

  const toggleMic = () => {
    if (useServer) {
      if (recorder.state === "recording") recorder.stop();
      else void recorder.start();
    } else if (browser.state === "listening") {
      browser.stop();
    } else {
      browser.start();
    }
  };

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

  const micMessage = unsupported ? t.chat.micUnsupported : denied ? t.chat.micDenied : null;
  const engine = useServer
    ? format(t.chat.engineServer, { model: serverVoice?.model ?? "" })
    : t.chat.engineBrowser;

  let status: string | null = null;
  if (transcribing) status = t.chat.transcribing;
  else if (useServer && recorder.state === "recording")
    status = format(t.chat.recording, { seconds: recorder.seconds, max: maxSeconds });
  else if (!useServer && browser.state === "listening") status = browser.interim || t.chat.listening;

  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      {status ? (
        <div aria-live="polite" className="flex items-center gap-2 text-sm font-semibold text-danger-700">
          <span className={`h-2.5 w-2.5 rounded-full ${transcribing ? "bg-brass-700" : "bg-danger-700"} animate-pulse`} />
          <span className="flex-1">{status}</span>
          {useServer && recorder.state === "recording" ? (
            <button
              type="button"
              onClick={recorder.cancel}
              className="rounded-lg px-2 py-1 text-xs font-semibold text-navy-800 hover:bg-navy-50"
            >
              {t.chat.cancelRecording}
            </button>
          ) : null}
        </div>
      ) : null}
      <div className="flex items-end gap-2">
        <button
          type="button"
          onClick={toggleMic}
          disabled={(disabled && !listening) || unsupported}
          aria-pressed={listening}
          aria-label={listening ? t.chat.micStop : t.chat.micStart}
          title={micMessage ?? (listening ? t.chat.micStop : t.chat.micStart)}
          className={`inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-cream-50 shadow transition disabled:cursor-not-allowed disabled:opacity-40 ${
            listening ? "bg-danger-700 ring-4 ring-danger-700/25" : "bg-brass-700 hover:bg-brass-500"
          }`}
        >
          {listening ? <StopIcon /> : <MicIcon />}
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
      <p className="flex flex-wrap justify-between gap-x-3 text-xs text-navy-700">
        <span>{micMessage ?? (llmAvailable ? t.chat.languageHintAll : t.chat.languageHint)}</span>
        <span className="font-semibold">{engine}</span>
      </p>
    </form>
  );
}
