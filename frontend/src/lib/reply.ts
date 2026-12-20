import { format } from "../i18n/languages";
import type { Messages } from "../i18n/locales/en";
import type { AssistantEntry } from "../hooks/useAssessment";
import { formatValue } from "./format";
import type { CapturedFact, FactName, QuestionPrompt } from "./types";

export interface NotedFact {
  fact: FactName;
  label: string;
  value: string;
  uncertain: boolean;
  byModel: boolean;
}

export interface Reply {
  lines: string[];
  noted: NotedFact[];
  pathway: string | null;
  question: string | null;
  questionReason: QuestionPrompt["reason"] | null;
  spoken: string;
}

export function questionText(question: QuestionPrompt, t: Messages): string {
  const specific = (t.questions as Partial<Record<FactName, string>>)[question.fact];
  return specific ?? format(t.chat.genericQuestion, { label: t.facts[question.fact] });
}

function noted(captured: CapturedFact[], t: Messages): NotedFact[] {
  return captured
    .filter((item) => !item.declared_unknown && (item.value !== null || item.candidates.length > 0))
    .map((item) => ({
      fact: item.fact,
      label: t.facts[item.fact],
      value:
        item.value !== null
          ? formatValue(item.kind, item.value, t)
          : item.candidates.map((candidate) => formatValue(item.kind, candidate, t)).join(" / "),
      uncertain: item.status !== "confirmed",
      byModel: item.method === "llm",
    }));
}

function questionLine(question: QuestionPrompt | null, t: Messages): string | null {
  if (!question) return null;
  if (question.reason === "conflict") return format(t.chat.conflict, { label: t.facts[question.fact] });
  return questionText(question, t);
}

export function composeReply(entry: AssistantEntry, t: Messages): Reply {
  const lines: string[] = [];
  let facts: NotedFact[] = [];
  let pathway: string | null = null;
  let question: QuestionPrompt | null = null;

  if (entry.kind === "greeting") {
    lines.push(t.chat.greeting);
    question = entry.question;
  } else if (entry.kind === "error") {
    const messages = {
      expired: t.chat.expired,
      sendError: t.chat.sendError,
      noSpeech: t.chat.noSpeech,
      voiceFailed: t.chat.voiceFailed,
    };
    lines.push(messages[entry.reason]);
  } else {
    const { turn } = entry;
    question = entry.question;
    if (turn.kind === "message" && !turn.understood) {
      lines.push(t.chat.notUnderstood);
    } else if (turn.captured.some((item) => item.declared_unknown)) {
      lines.push(t.chat.markedUnknown);
    } else if (turn.kind === "edit" || turn.kind === "observation") {
      lines.push(t.chat.updated);
    }
    facts = noted(turn.captured, t);
    if (!question) {
      if (entry.status === "DETERMINED" && entry.pathway) {
        lines.push(t.chat.determined);
        pathway = t.decision.pathways[entry.pathway];
      } else if (entry.status === "HUMAN_REVIEW") {
        lines.push(t.chat.humanReview);
      }
    }
  }

  const prompt = questionLine(question, t);
  const reason = question?.reason ?? null;
  const spokenParts = [
    ...lines,
    facts.length ? `${t.chat.noted} ${facts.map((f) => `${f.label}: ${f.value}`).join(", ")}` : "",
    pathway ?? "",
    reason === "clarification" && prompt ? `${t.chat.clarify} ${prompt}` : (prompt ?? ""),
  ];
  return {
    lines,
    noted: facts,
    pathway,
    question: prompt,
    questionReason: reason,
    spoken: spokenParts.filter(Boolean).join(" "),
  };
}
