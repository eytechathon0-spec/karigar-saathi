import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  createSession,
  deleteSession,
  editFact,
  getSession,
  sendAnswer,
  sendMessage,
  sendObservation,
} from "../lib/api";
import type {
  DecisionStatus,
  FactKind,
  FactName,
  FactValue,
  InputMode,
  ObservationInput,
  Pathway,
  QuestionPrompt,
  SessionView,
  TurnResponse,
  TurnSummary,
} from "../lib/types";

const SESSION_KEY = "karigar-saathi.session";

export type UserEntry =
  | { id: string; role: "user"; kind: "text"; text: string; mode: InputMode }
  | { id: string; role: "user"; kind: "answer"; fact: FactName; factKind: FactKind; value: FactValue; unknown: boolean }
  | { id: string; role: "user"; kind: "edit"; fact: FactName; factKind: FactKind; value: FactValue }
  | { id: string; role: "user"; kind: "document"; fact: FactName; factKind: FactKind; value: FactValue; reference: string };

export type AssistantEntry =
  | { id: string; role: "assistant"; kind: "greeting"; question: QuestionPrompt | null }
  | {
      id: string;
      role: "assistant";
      kind: "turn";
      turn: TurnSummary;
      question: QuestionPrompt | null;
      status: DecisionStatus;
      pathway: Pathway | null;
      changed: boolean;
    }
  | { id: string; role: "assistant"; kind: "error"; reason: "sendError" | "expired" };

export type ChatEntry = UserEntry | AssistantEntry;

type UserEntryInput =
  | Omit<Extract<UserEntry, { kind: "text" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "answer" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "edit" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "document" }>, "id" | "role">;

let counter = 0;
function nextId(): string {
  counter += 1;
  return `${Date.now().toString(36)}-${counter}`;
}

function readStoredSession(): string | null {
  try {
    return window.sessionStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

function storeSession(id: string | null): void {
  try {
    if (id) window.sessionStorage.setItem(SESSION_KEY, id);
    else window.sessionStorage.removeItem(SESSION_KEY);
  } catch {
    return;
  }
}

function restoreEntries(session: SessionView): ChatEntry[] {
  const entries: ChatEntry[] = [{ id: nextId(), role: "assistant", kind: "greeting", question: null }];
  for (const turn of session.turns) {
    if (turn.kind === "message" && turn.text) {
      entries.push({ id: nextId(), role: "user", kind: "text", text: turn.text, mode: turn.input_mode ?? "typed" });
    }
  }
  const last = session.turns.at(-1);
  if (last) {
    entries.push({
      id: nextId(),
      role: "assistant",
      kind: "turn",
      turn: last,
      question: session.question,
      status: session.decision.status,
      pathway: session.decision.pathway,
      changed: false,
    });
  } else {
    entries[0] = { id: entries[0].id, role: "assistant", kind: "greeting", question: session.question };
  }
  return entries;
}

export function useAssessment() {
  const [session, setSession] = useState<SessionView | null>(null);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [busy, setBusy] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const sessionRef = useRef<SessionView | null>(null);

  const apply = useCallback((next: SessionView | null) => {
    sessionRef.current = next;
    setSession(next);
    storeSession(next?.id ?? null);
  }, []);

  const start = useCallback(async () => {
    setBusy(true);
    setStartError(null);
    try {
      const previous = sessionRef.current;
      if (previous) {
        deleteSession(previous.id).catch(() => undefined);
      }
      const created = await createSession();
      apply(created);
      setEntries([{ id: nextId(), role: "assistant", kind: "greeting", question: created.question }]);
      return created;
    } catch (error) {
      setStartError(error instanceof Error ? error.message : "error");
      return null;
    } finally {
      setBusy(false);
    }
  }, [apply]);

  const bootedRef = useRef(false);

  useEffect(() => {
    if (bootedRef.current) return;
    bootedRef.current = true;
    const stored = readStoredSession();
    const boot = async () => {
      if (stored) {
        try {
          const restored = await getSession(stored);
          apply(restored);
          setEntries(restoreEntries(restored));
          return;
        } catch {
          storeSession(null);
        }
      }
      await start();
    };
    void boot();
  }, [apply, start]);

  const run = useCallback(
    async (user: UserEntryInput, call: (id: string) => Promise<TurnResponse>) => {
      const current = sessionRef.current;
      if (!current) return false;
      const userEntry = { ...user, id: nextId(), role: "user" } as UserEntry;
      setEntries((list) => [...list, userEntry]);
      setBusy(true);
      try {
        const response = await call(current.id);
        const before = current.decision;
        const after = response.session.decision;
        apply(response.session);
        setEntries((list) => [
          ...list,
          {
            id: nextId(),
            role: "assistant",
            kind: "turn",
            turn: response.turn,
            question: response.session.question,
            status: after.status,
            pathway: after.pathway,
            changed: before.status !== after.status || before.pathway !== after.pathway,
          },
        ]);
        return true;
      } catch (error) {
        const expired = error instanceof ApiError && error.status === 404;
        setEntries((list) => [
          ...list,
          { id: nextId(), role: "assistant", kind: "error", reason: expired ? "expired" : "sendError" },
        ]);
        if (expired) apply(null);
        return false;
      } finally {
        setBusy(false);
      }
    },
    [apply],
  );

  const say = useCallback(
    (text: string, mode: InputMode) => run({ kind: "text", text, mode }, (id) => sendMessage(id, text, mode)),
    [run],
  );

  const answer = useCallback(
    (fact: FactName, factKind: FactKind, value: FactValue, unknown = false) =>
      run({ kind: "answer", fact, factKind, value, unknown }, (id) => sendAnswer(id, fact, value, unknown)),
    [run],
  );

  const edit = useCallback(
    (fact: FactName, factKind: FactKind, value: FactValue) =>
      run({ kind: "edit", fact, factKind, value }, (id) => editFact(id, fact, value)),
    [run],
  );

  const observe = useCallback(
    (observation: ObservationInput, factKind: FactKind, reference: string) =>
      run(
        { kind: "document", fact: observation.fact, factKind, value: observation.value, reference },
        (id) => sendObservation(id, observation),
      ),
    [run],
  );

  return { session, entries, busy, startError, start, say, answer, edit, observe };
}

export type Assessment = ReturnType<typeof useAssessment>;
