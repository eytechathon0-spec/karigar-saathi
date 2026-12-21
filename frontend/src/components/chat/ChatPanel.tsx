import { useEffect, useRef, useState } from "react";
import type { Assessment, AssistantEntry, ChatEntry, PendingTranscript, UserEntry } from "../../hooks/useAssessment";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { formatValue } from "../../lib/format";
import { composeReply } from "../../lib/reply";
import { fetchSpokenAudio } from "../../lib/api";
import { readAloud, speechSynthesisAvailable, stopSpeaking } from "../../lib/speech";
import type { FactValue, InputMode, SpeechStatus } from "../../lib/types";
import { Composer } from "./Composer";
import { QuickAnswer } from "./QuickAnswer";

const SPEAK_KEY = "karigar-saathi.speak";

function readSpeakPreference(): boolean {
  try {
    return window.localStorage.getItem(SPEAK_KEY) === "1";
  } catch {
    return false;
  }
}

function UserBubble({ entry }: { entry: UserEntry }) {
  const { t } = useI18n();
  let body: string;
  let tag: string | null = null;
  let footnote: string | null = null;
  if (entry.kind === "text") {
    body = entry.text;
    tag = entry.mode === "spoken" ? t.sources.spoken : null;
    if (entry.speech) {
      footnote = format(t.chat.heardVia, {
        model: entry.speech.model,
        confidence: entry.speech.confidence === null ? "–" : Math.round(entry.speech.confidence * 100),
      });
    }
  } else if (entry.kind === "answer") {
    body = entry.unknown
      ? `${t.facts[entry.fact]}: ${t.common.dontKnow}`
      : `${t.facts[entry.fact]}: ${formatValue(entry.factKind, entry.value, t)}`;
  } else if (entry.kind === "edit") {
    tag = t.sources.manual_edit;
    body = `${t.facts[entry.fact]}: ${formatValue(entry.factKind, entry.value, t)}`;
  } else if (entry.kind === "upload") {
    tag = t.sources.document;
    body = format(t.docs.usedFrom, { document: entry.label });
  } else {
    tag = `${t.sources.document} · ${t.demo.label}`;
    body = `${entry.reference} → ${t.facts[entry.fact]}: ${formatValue(entry.factKind, entry.value, t)}`;
  }
  return (
    <div className="anim-from-end flex justify-end">
      <div className="keep-dark max-w-[85%] rounded-2xl rounded-ee-md bg-ink-800 px-4 py-2.5 text-paper-50">
        {tag ? <p className="mb-0.5 text-xs font-semibold text-brass-300">{tag}</p> : null}
        <p className="whitespace-pre-wrap break-words">{body}</p>
        {footnote ? <p className="mt-1 text-[11px] text-brass-100">{footnote}</p> : null}
      </div>
    </div>
  );
}

function PendingCard({
  pending,
  disabled,
  onSend,
  onDiscard,
}: {
  pending: PendingTranscript;
  disabled: boolean;
  onSend: (text: string) => void;
  onDiscard: () => void;
}) {
  const { t } = useI18n();
  const [text, setText] = useState(pending.text);
  return (
    <section aria-label={t.chat.heardTitle} className="rounded-2xl border border-warning-700/40 bg-warning-50 p-3">
      <p className="font-semibold text-ink-900">{t.chat.heardTitle}</p>
      <p className="text-sm text-warning-700">
        {pending.reason === "possible_silence" ? t.chat.silenceHelp : t.chat.heardHelp}
      </p>
      <textarea
        value={text}
        rows={2}
        onChange={(event) => setText(event.target.value)}
        className="mt-2 w-full resize-none rounded-xl border border-ink-700/30 bg-surface px-3 py-2 text-base text-ink-900"
      />
      <div className="mt-2 flex flex-wrap gap-2">
        <button
          type="button"
          disabled={disabled || !text.trim()}
          onClick={() => onSend(text)}
          className="min-h-11 rounded-full bg-ink-800 px-5 text-sm font-semibold text-paper-50 disabled:opacity-50"
        >
          {t.chat.sendHeard}
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onDiscard}
          className="min-h-11 rounded-full border border-ink-700/30 bg-surface px-5 text-sm font-semibold text-ink-800"
        >
          {t.chat.discard}
        </button>
      </div>
    </section>
  );
}

function AssistantBubble({ entry }: { entry: AssistantEntry }) {
  const { t } = useI18n();
  const reply = composeReply(entry, t);
  const tone =
    entry.kind === "error" ? "border-danger-700/40 bg-danger-50" : "border-ink-100 bg-surface";
  return (
    <div className="anim-from-start flex justify-start">
      <div className={`max-w-[90%] rounded-2xl rounded-es-md border px-4 py-3 ${tone}`}>
        <p className="mb-1 text-xs font-semibold text-brass-700">{t.chat.assistant}</p>
        {reply.lines.map((line) => (
          <p key={line} className="text-ink-900">
            {line}
          </p>
        ))}
        {reply.noted.length ? (
          <div className="mt-2">
            <p className="text-sm font-semibold text-ink-700">{t.chat.noted}</p>
            <ul className="mt-1 flex flex-wrap gap-1.5">
              {reply.noted.map((item) => (
                <li
                  key={item.fact}
                  className={`rounded-full px-2.5 py-1 text-sm ${
                    item.uncertain ? "bg-warning-50 text-warning-700 ring-1 ring-warning-700/30" : "bg-success-50 text-success-700"
                  }`}
                >
                  <span className="font-semibold">{item.label}:</span> {item.value}
                  {item.uncertain ? " ?" : ""}
                  {item.byModel ? (
                    <span
                      title={t.chat.aiTitle}
                      className="ms-1.5 rounded bg-ink-800 px-1 py-px align-middle text-[10px] font-bold text-paper-50"
                    >
                      {t.chat.aiBadge}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {reply.pathway ? (
          <p className="mt-2 rounded-lg border border-brass-500/50 bg-brass-100 px-3 py-2 font-semibold text-brass-900">{reply.pathway}</p>
        ) : null}
        {reply.question ? (
          <p className="mt-2 text-lg font-semibold leading-snug text-ink-900">
            {reply.questionReason === "clarification" ? (
              <span className="me-1 text-warning-700">{t.chat.clarify}</span>
            ) : null}
            {reply.question}
          </p>
        ) : null}
      </div>
    </div>
  );
}

interface ChatPanelProps {
  assessment: Assessment;
  states: string[];
  llmAvailable: boolean;
  speechStatus: SpeechStatus | null;
  onVoiceUnavailable: () => void;
  onOpenApplication?: () => void;
}

export function ChatPanel({
  assessment,
  states,
  llmAvailable,
  speechStatus,
  onVoiceUnavailable,
  onOpenApplication,
}: ChatPanelProps) {
  const { t, language } = useI18n();
  const { session, entries, busy, say, answer, voice, pending, transcribing, confirmPending, discardPending } =
    assessment;
  const [speakReplies, setSpeakReplies] = useState(readSpeakPreference);
  const endRef = useRef<HTMLDivElement>(null);
  const spokenRef = useRef<string | null>(null);
  const [voiceNotice, setVoiceNotice] = useState<"no_voice" | "failed" | null>(null);
  const serverVoice = speechStatus?.read_aloud_available === true;
  const canReadAloud = speechSynthesisAvailable() || serverVoice;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries.length, busy]);

  useEffect(() => {
    const last: ChatEntry | undefined = entries.at(-1);
    if (!speakReplies || !last || last.role !== "assistant" || spokenRef.current === last.id) return;
    spokenRef.current = last.id;
    void readAloud(composeReply(last, t).spoken, {
      speechLang: language.speech,
      language: language.code,
      server: serverVoice,
      fetchAudio: fetchSpokenAudio,
    }).then((outcome) => {
      if (outcome === "stopped") return;
      setVoiceNotice(outcome === "no_voice" || outcome === "failed" ? outcome : null);
    });
  }, [entries, speakReplies, t, language.speech, language.code, serverVoice]);

  useEffect(() => {
    setVoiceNotice(null);
  }, [language.code]);

  useEffect(() => () => stopSpeaking(), []);

  const toggleSpeak = (next: boolean) => {
    setSpeakReplies(next);
    const last = entries.at(-1);
    spokenRef.current = last?.id ?? null;
    if (!next) {
      stopSpeaking();
      setVoiceNotice(null);
    }
    try {
      window.localStorage.setItem(SPEAK_KEY, next ? "1" : "0");
    } catch {
      return;
    }
  };

  const question = session?.question ?? null;
  const notNeeded = new Set(session?.decision.not_needed_for_pathway ?? []);
  const relevant = (session?.facts ?? []).filter((f) => f.core && !notNeeded.has(f.name));
  const known = relevant.filter((f) => f.status === "confirmed").length;
  const progress = relevant.length ? Math.round((known / relevant.length) * 100) : 0;
  const lastEntry = entries.at(-1);
  const showQuick =
    pending === null && question !== null && lastEntry?.role === "assistant" && lastEntry.kind !== "error";
  const questionFact = question ? session?.facts.find((f) => f.name === question.fact) : undefined;

  const onAnswer = (value: FactValue, unknown: boolean) => {
    if (!question) return;
    void answer(question.fact, question.kind, value, unknown);
  };
  const onSend = (text: string, mode: InputMode) => {
    void say(text, mode, language.code);
  };
  const onVoice = (audio: Blob) => {
    void voice(audio, language.code).then((outcome) => {
      if (outcome === "unavailable") onVoiceUnavailable();
    });
  };

  return (
    <section aria-label={t.chat.title} className="flex h-full min-h-0 flex-col overflow-hidden rounded-2xl bg-paper-100/60 ring-1 ring-ink-100">
      <div className="flex items-center justify-between gap-3 border-b border-ink-100 px-4 py-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-bold text-ink-900">{t.chat.title}</h2>
          {session ? (
            <div className="mt-1 flex items-center gap-2">
              <div
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                aria-label={format(t.chat.progress, { known, total: relevant.length })}
                className="h-2 w-32 overflow-hidden rounded-full bg-ink-100"
              >
                <div className="h-full rounded-full bg-success-700 transition-all duration-500" style={{ width: `${progress}%` }} />
              </div>
              <span className="text-xs text-ink-700">{format(t.chat.progress, { known, total: relevant.length })}</span>
            </div>
          ) : null}
        </div>
        {canReadAloud ? (
          <label className="flex cursor-pointer items-center gap-2 text-sm text-ink-700">
            <input
              type="checkbox"
              className="h-4 w-4 accent-ink-800"
              checked={speakReplies}
              onChange={(event) => toggleSpeak(event.target.checked)}
            />
            {t.chat.speakReplies}
          </label>
        ) : null}
      </div>
      {speakReplies && voiceNotice ? (
        <p role="status" className="border-b border-brass-100 bg-warning-50 px-4 py-2 text-xs text-warning-700">
          {voiceNotice === "no_voice" ? format(t.chat.noVoice, { language: language.nativeName }) : t.chat.readAloudFailed}
        </p>
      ) : null}
      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
        {entries.map((entry) =>
          entry.role === "user" ? (
            <UserBubble key={entry.id} entry={entry} />
          ) : (
            <AssistantBubble key={entry.id} entry={entry} />
          ),
        )}
        {session?.application_available && !busy && onOpenApplication ? (
          <div className="anim-from-start flex justify-start">
            <div className="plate max-w-[90%] rounded-2xl rounded-es-md px-4 py-3">
              <p className="engraved relative font-semibold text-brass-900">{t.application.chatPrompt}</p>
              <button
                type="button"
                onClick={onOpenApplication}
                className="keep-dark relative mt-2.5 inline-flex min-h-10 items-center rounded-xl bg-ink-900 px-4 font-semibold text-brass-300 hover:bg-ink-800"
              >
                {t.application.openFromChat}
              </button>
            </div>
          </div>
        ) : null}
        {busy ? (
          <div className="anim-from-start flex justify-start">
            <p className="flex items-center gap-2 rounded-2xl bg-surface px-4 py-2.5 text-sm text-ink-700 ring-1 ring-ink-100">
              <span className="typing-dots text-brass-700" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>
              <span>{t.chat.thinking}</span>
            </p>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>
      <div className="space-y-3 border-t border-ink-100 bg-paper-50/80 px-4 py-3">
        {pending ? (
          <PendingCard
            key={pending.text}
            pending={pending}
            disabled={busy}
            onSend={(text) => void confirmPending(text, language.code)}
            onDiscard={discardPending}
          />
        ) : null}
        {showQuick && question ? (
          <QuickAnswer question={question} fact={questionFact} states={states} disabled={busy} onAnswer={onAnswer} />
        ) : null}
        <Composer
          disabled={busy || !session}
          transcribing={transcribing}
          llmAvailable={llmAvailable}
          serverVoice={speechStatus}
          onSend={onSend}
          onVoice={onVoice}
        />
      </div>
    </section>
  );
}
