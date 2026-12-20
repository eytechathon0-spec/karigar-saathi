import { useEffect, useRef, useState } from "react";
import type { Assessment, AssistantEntry, ChatEntry, UserEntry } from "../../hooks/useAssessment";
import { useI18n } from "../../i18n/useI18n";
import { formatValue } from "../../lib/format";
import { composeReply } from "../../lib/reply";
import { speak, speechSynthesisAvailable, stopSpeaking } from "../../lib/speech";
import type { FactValue, InputMode } from "../../lib/types";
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
  if (entry.kind === "text") {
    body = entry.text;
    tag = entry.mode === "spoken" ? t.sources.spoken : null;
  } else if (entry.kind === "answer") {
    body = entry.unknown
      ? `${t.facts[entry.fact]}: ${t.common.dontKnow}`
      : `${t.facts[entry.fact]}: ${formatValue(entry.factKind, entry.value, t)}`;
  } else if (entry.kind === "edit") {
    tag = t.sources.manual_edit;
    body = `${t.facts[entry.fact]}: ${formatValue(entry.factKind, entry.value, t)}`;
  } else {
    tag = `${t.sources.document} · ${t.demo.label}`;
    body = `${entry.reference} → ${t.facts[entry.fact]}: ${formatValue(entry.factKind, entry.value, t)}`;
  }
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-ee-md bg-navy-800 px-4 py-2.5 text-cream-50 shadow-sm">
        {tag ? <p className="mb-0.5 text-[11px] font-semibold uppercase tracking-wide text-brass-100">{tag}</p> : null}
        <p className="whitespace-pre-wrap break-words">{body}</p>
      </div>
    </div>
  );
}

function AssistantBubble({ entry }: { entry: AssistantEntry }) {
  const { t } = useI18n();
  const reply = composeReply(entry, t);
  const tone =
    entry.kind === "error" ? "border-danger-700/40 bg-danger-50" : "border-navy-100 bg-white";
  return (
    <div className="flex justify-start">
      <div className={`max-w-[90%] rounded-2xl rounded-es-md border px-4 py-3 shadow-sm ${tone}`}>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-brass-700">{t.chat.assistant}</p>
        {reply.lines.map((line) => (
          <p key={line} className="text-navy-900">
            {line}
          </p>
        ))}
        {reply.noted.length ? (
          <div className="mt-2">
            <p className="text-sm font-semibold text-navy-700">{t.chat.noted}</p>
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
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {reply.pathway ? (
          <p className="mt-2 rounded-xl bg-navy-800 px-3 py-2 font-semibold text-cream-50">{reply.pathway}</p>
        ) : null}
        {reply.question ? (
          <p className="mt-2 text-lg font-semibold leading-snug text-navy-900">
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
}

export function ChatPanel({ assessment, states }: ChatPanelProps) {
  const { t, language } = useI18n();
  const { session, entries, busy, say, answer } = assessment;
  const [speakReplies, setSpeakReplies] = useState(readSpeakPreference);
  const endRef = useRef<HTMLDivElement>(null);
  const spokenRef = useRef<string | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries.length, busy]);

  useEffect(() => {
    const last: ChatEntry | undefined = entries.at(-1);
    if (!speakReplies || !last || last.role !== "assistant" || spokenRef.current === last.id) return;
    spokenRef.current = last.id;
    speak(composeReply(last, t).spoken, language.speech);
  }, [entries, speakReplies, t, language.speech]);

  useEffect(() => () => stopSpeaking(), []);

  const toggleSpeak = (next: boolean) => {
    setSpeakReplies(next);
    const last = entries.at(-1);
    spokenRef.current = last?.id ?? null;
    if (!next) stopSpeaking();
    try {
      window.localStorage.setItem(SPEAK_KEY, next ? "1" : "0");
    } catch {
      return;
    }
  };

  const question = session?.question ?? null;
  const lastEntry = entries.at(-1);
  const showQuick = question !== null && lastEntry?.role === "assistant" && lastEntry.kind !== "error";
  const questionFact = question ? session?.facts.find((f) => f.name === question.fact) : undefined;

  const onAnswer = (value: FactValue, unknown: boolean) => {
    if (!question) return;
    void answer(question.fact, question.kind, value, unknown);
  };
  const onSend = (text: string, mode: InputMode) => {
    void say(text, mode);
  };

  return (
    <section aria-label={t.chat.title} className="flex h-full min-h-0 flex-col rounded-3xl bg-cream-100/70 ring-1 ring-navy-100">
      <div className="flex items-center justify-between gap-3 border-b border-navy-100 px-4 py-3">
        <h2 className="text-lg font-bold text-navy-900">{t.chat.title}</h2>
        {speechSynthesisAvailable() ? (
          <label className="flex cursor-pointer items-center gap-2 text-sm text-navy-700">
            <input
              type="checkbox"
              className="h-4 w-4 accent-navy-800"
              checked={speakReplies}
              onChange={(event) => toggleSpeak(event.target.checked)}
            />
            {t.chat.speakReplies}
          </label>
        ) : null}
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
        {entries.map((entry) =>
          entry.role === "user" ? (
            <UserBubble key={entry.id} entry={entry} />
          ) : (
            <AssistantBubble key={entry.id} entry={entry} />
          ),
        )}
        {busy ? (
          <div className="flex justify-start">
            <p className="rounded-2xl bg-white px-4 py-2 text-sm text-navy-700 shadow-sm ring-1 ring-navy-100">
              <span className="inline-block animate-pulse">{t.chat.thinking}</span>
            </p>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>
      <div className="space-y-3 border-t border-navy-100 bg-cream-50/80 px-4 py-3">
        {showQuick && question ? (
          <QuickAnswer question={question} fact={questionFact} states={states} disabled={busy} onAnswer={onAnswer} />
        ) : null}
        <Composer disabled={busy || !session} onSend={onSend} />
      </div>
    </section>
  );
}
