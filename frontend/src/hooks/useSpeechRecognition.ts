import { useCallback, useEffect, useRef, useState } from "react";
import { recognitionConstructor, type Recognition } from "../lib/speech";

export type MicState = "idle" | "listening" | "unsupported" | "denied";

const END_SILENCE_MS = 1500;
const NO_SPEECH_MS = 7000;

export function useSpeechRecognition(lang: string, onFinal: (text: string) => void) {
  const [state, setState] = useState<MicState>(() => (recognitionConstructor() ? "idle" : "unsupported"));
  const [interim, setInterim] = useState("");
  const recognitionRef = useRef<Recognition | null>(null);
  const silenceTimerRef = useRef<number | null>(null);
  const onFinalRef = useRef(onFinal);

  useEffect(() => {
    onFinalRef.current = onFinal;
  }, [onFinal]);

  const clearSilence = () => {
    if (silenceTimerRef.current !== null) {
      window.clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
  };

  const stop = useCallback(() => {
    recognitionRef.current?.stop();
  }, []);

  const start = useCallback(() => {
    const Ctor = recognitionConstructor();
    if (!Ctor) {
      setState("unsupported");
      return;
    }
    recognitionRef.current?.abort();
    const recognition = new Ctor();
    recognition.lang = lang;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    let finalText = "";
    let pending = "";
    const waitFor = (ms: number) => {
      clearSilence();
      silenceTimerRef.current = window.setTimeout(() => recognition.stop(), ms);
    };
    recognition.onresult = (event) => {
      pending = "";
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index];
        if (result.isFinal) finalText += result[0].transcript;
        else pending += result[0].transcript;
      }
      setInterim(`${finalText}${pending}`);
      waitFor(END_SILENCE_MS);
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") setState("denied");
    };
    recognition.onend = () => {
      clearSilence();
      recognitionRef.current = null;
      setInterim("");
      setState((current) => (current === "listening" ? "idle" : current));
      const text = (finalText || pending).trim();
      if (text) onFinalRef.current(text);
    };
    recognitionRef.current = recognition;
    setInterim("");
    setState("listening");
    try {
      recognition.start();
      waitFor(NO_SPEECH_MS);
    } catch {
      recognitionRef.current = null;
      setState("idle");
    }
  }, [lang]);

  useEffect(
    () => () => {
      clearSilence();
      recognitionRef.current?.abort();
    },
    [],
  );

  return { state, interim, start, stop };
}
