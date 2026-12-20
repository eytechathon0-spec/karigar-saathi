import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  applyDocument,
  createSession,
  deleteSession,
  editFact,
  getSession,
  removeDocument,
  sendAnswer,
  sendMessage,
  sendObservation,
  sendVoice,
  uploadDocument,
} from "../lib/api";
import type {
  DecisionStatus,
  DocumentType,
  DocumentView,
  FactKind,
  FactName,
  FactValue,
  InputMode,
  ObservationInput,
  Pathway,
  QuestionPrompt,
  SessionView,
  SpeechMeta,
  TurnResponse,
  TurnSummary,
  VoiceTurnResponse,
} from "../lib/types";

const SESSION_KEY = "karigar-saathi.session";

export type UserEntry =
  | { id: string; role: "user"; kind: "text"; text: string; mode: InputMode; speech?: SpeechMeta | null }
  | { id: string; role: "user"; kind: "answer"; fact: FactName; factKind: FactKind; value: FactValue; unknown: boolean }
  | { id: string; role: "user"; kind: "edit"; fact: FactName; factKind: FactKind; value: FactValue }
  | { id: string; role: "user"; kind: "document"; fact: FactName; factKind: FactKind; value: FactValue; reference: string }
  | { id: string; role: "user"; kind: "upload"; label: string; facts: string[] };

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
  | { id: string; role: "assistant"; kind: "error"; reason: ErrorReason };

export type ErrorReason = "sendError" | "expired" | "noSpeech" | "voiceFailed";

export interface PendingTranscript {
  text: string;
  speech: SpeechMeta;
  reason: VoiceTurnResponse["reason"];
}

export type VoiceOutcome = "processed" | "confirm" | "failed" | "unavailable";

export type ChatEntry = UserEntry | AssistantEntry;

type UserEntryInput =
  | Omit<Extract<UserEntry, { kind: "text" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "answer" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "edit" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "document" }>, "id" | "role">
  | Omit<Extract<UserEntry, { kind: "upload" }>, "id" | "role">;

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

export function storeSession(id: string | null): void {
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
  const [transcribing, setTranscribing] = useState(false);
  const [pending, setPending] = useState<PendingTranscript | null>(null);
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
      setPending(null);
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

  const pushTurn = useCallback(
    (before: SessionView, response: TurnResponse) => {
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
          changed: before.decision.status !== after.status || before.decision.pathway !== after.pathway,
        },
      ]);
    },
    [apply],
  );

  const pushError = useCallback((reason: ErrorReason) => {
    setEntries((list) => [...list, { id: nextId(), role: "assistant", kind: "error", reason }]);
  }, []);

  const run = useCallback(
    async (user: UserEntryInput, call: (id: string) => Promise<TurnResponse>) => {
      const current = sessionRef.current;
      if (!current) return false;
      const userEntry = { ...user, id: nextId(), role: "user" } as UserEntry;
      setEntries((list) => [...list, userEntry]);
      setBusy(true);
      try {
        const response = await call(current.id);
        pushTurn(current, response);
        return true;
      } catch (error) {
        const expired = error instanceof ApiError && error.status === 404;
        pushError(expired ? "expired" : "sendError");
        if (expired) apply(null);
        return false;
      } finally {
        setBusy(false);
      }
    },
    [apply, pushError, pushTurn],
  );

  const voice = useCallback(
    async (audio: Blob, language: string): Promise<VoiceOutcome> => {
      const current = sessionRef.current;
      if (!current) return "failed";
      setPending(null);
      setBusy(true);
      setTranscribing(true);
      try {
        const response = await sendVoice(current.id, audio, language);
        if (response.needs_confirmation || !response.result) {
          setPending({ text: response.transcript, speech: response.speech, reason: response.reason });
          return "confirm";
        }
        const result = response.result;
        setEntries((list) => [
          ...list,
          { id: nextId(), role: "user", kind: "text", text: result.turn.text ?? response.transcript, mode: "spoken", speech: response.speech },
        ]);
        pushTurn(current, result);
        return "processed";
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          pushError("expired");
          apply(null);
          return "failed";
        }
        if (error instanceof ApiError && error.code === "speech_no_speech") {
          pushError("noSpeech");
          return "failed";
        }
        pushError("voiceFailed");
        return error instanceof ApiError && error.status === 503 ? "unavailable" : "failed";
      } finally {
        setTranscribing(false);
        setBusy(false);
      }
    },
    [apply, pushError, pushTurn],
  );

  const confirmPending = useCallback(
    (text: string, language?: string) => {
      const trimmed = text.trim();
      setPending(null);
      if (!trimmed) return Promise.resolve(false);
      return run({ kind: "text", text: trimmed, mode: "spoken" }, (id) =>
        sendMessage(id, trimmed, "spoken", language),
      );
    },
    [run],
  );

  const discardPending = useCallback(() => setPending(null), []);

  const say = useCallback(
    (text: string, mode: InputMode, language?: string) =>
      run({ kind: "text", text, mode }, (id) => sendMessage(id, text, mode, language)),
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

  const upload = useCallback(
    async (file: File, documentType?: DocumentType): Promise<DocumentView | ApiError> => {
      const current = sessionRef.current;
      if (!current) return new ApiError(0, "no_session", "No assessment");
      try {
        const response = await uploadDocument(current.id, file, documentType);
        apply(response.session);
        return response.document;
      } catch (error) {
        if (error instanceof ApiError) {
          if (error.status === 404) apply(null);
          return error;
        }
        return new ApiError(0, "network_error", "Upload failed");
      }
    },
    [apply],
  );

  const addFromDocument = useCallback(
    (document: DocumentView, facts?: FactName[]) =>
      run(
        {
          kind: "upload",
          label: document.label,
          facts: document.facts
            .filter((item) => !item.applied && (!facts || facts.includes(item.fact)))
            .map((item) => `${item.label}: ${item.display}`),
        },
        (id) => applyDocument(id, document.id, facts),
      ),
    [run],
  );

  const dropDocument = useCallback(
    async (documentId: string) => {
      const current = sessionRef.current;
      if (!current) return;
      try {
        apply(await removeDocument(current.id, documentId));
      } catch {
        return;
      }
    },
    [apply],
  );

  return {
    session,
    entries,
    upload,
    addFromDocument,
    dropDocument,
    busy,
    startError,
    transcribing,
    pending,
    start,
    say,
    answer,
    edit,
    observe,
    voice,
    confirmPending,
    discardPending,
  };
}

export type Assessment = ReturnType<typeof useAssessment>;
