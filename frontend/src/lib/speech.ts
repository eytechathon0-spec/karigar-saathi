interface RecognitionAlternative {
  transcript: string;
}

interface RecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: RecognitionAlternative;
}

interface RecognitionResultList {
  readonly length: number;
  [index: number]: RecognitionResult;
}

export interface RecognitionEvent {
  readonly resultIndex: number;
  readonly results: RecognitionResultList;
}

export interface RecognitionErrorEvent {
  readonly error: string;
}

export interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: RecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type RecognitionConstructor = new () => Recognition;

export function recognitionConstructor(): RecognitionConstructor | null {
  const scope = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null;
}

export function speechSynthesisAvailable(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
}

export type ReadAloudOutcome = "device" | "server" | "no_voice" | "failed" | "stopped";

interface ReadAloudOptions {
  speechLang: string;
  language: string;
  server: boolean;
  fetchAudio: (text: string, language: string, signal: AbortSignal) => Promise<Blob>;
}

const SERVER_FIRST = new Set(["hi-Latn"]);
let generation = 0;
let playing: { audio: HTMLAudioElement; url: string } | null = null;
let pendingFetch: AbortController | null = null;

function normalizeLang(lang: string): string {
  return lang.replace("_", "-").toLowerCase();
}

function waitForVoices(timeoutMs = 1200): Promise<SpeechSynthesisVoice[]> {
  if (!speechSynthesisAvailable()) return Promise.resolve([]);
  const synth = window.speechSynthesis;
  const ready = synth.getVoices();
  if (ready.length) return Promise.resolve(ready);
  return new Promise((resolve) => {
    const done = () => {
      synth.removeEventListener("voiceschanged", done);
      window.clearTimeout(timer);
      resolve(synth.getVoices());
    };
    const timer = window.setTimeout(done, timeoutMs);
    synth.addEventListener("voiceschanged", done);
  });
}

export function deviceVoice(voices: SpeechSynthesisVoice[], lang: string): SpeechSynthesisVoice | null {
  const wanted = normalizeLang(lang);
  const base = wanted.split("-")[0];
  return (
    voices.find((v) => normalizeLang(v.lang) === wanted) ??
    voices.find((v) => normalizeLang(v.lang).split("-")[0] === base) ??
    null
  );
}

function speakOnDevice(text: string, lang: string, voice: SpeechSynthesisVoice | null): void {
  const synth = window.speechSynthesis;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang;
  if (voice) utterance.voice = voice;
  utterance.rate = 0.95;
  synth.speak(utterance);
}

async function playFromServer(text: string, options: ReadAloudOptions, token: number): Promise<ReadAloudOutcome> {
  const controller = new AbortController();
  pendingFetch = controller;
  try {
    const blob = await options.fetchAudio(text, options.language, controller.signal);
    if (token !== generation) return "stopped";
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    playing = { audio, url };
    audio.addEventListener("ended", () => {
      if (playing?.audio === audio) {
        URL.revokeObjectURL(url);
        playing = null;
      }
    });
    await audio.play();
    return "server";
  } catch {
    return token === generation ? "failed" : "stopped";
  } finally {
    if (pendingFetch === controller) pendingFetch = null;
  }
}

export async function readAloud(text: string, options: ReadAloudOptions): Promise<ReadAloudOutcome> {
  stopSpeaking();
  const token = generation;
  if (!text.trim()) return "stopped";
  const voices = await waitForVoices();
  if (token !== generation) return "stopped";
  const voice = deviceVoice(voices, options.speechLang);
  const deviceUsable = speechSynthesisAvailable() && (voice !== null || voices.length === 0);
  const serverFirst = options.server && (voice === null || SERVER_FIRST.has(options.language));
  if (serverFirst) {
    const outcome = await playFromServer(text, options, token);
    if (outcome !== "failed") return outcome;
    if (voice === null) return "failed";
  }
  if (deviceUsable && (voice !== null || !options.server)) {
    speakOnDevice(text, options.speechLang, voice);
    return "device";
  }
  return "no_voice";
}

export function stopSpeaking(): void {
  generation += 1;
  pendingFetch?.abort();
  pendingFetch = null;
  if (playing) {
    playing.audio.pause();
    URL.revokeObjectURL(playing.url);
    playing = null;
  }
  if (speechSynthesisAvailable()) window.speechSynthesis.cancel();
}
