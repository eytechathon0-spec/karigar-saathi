import { useCallback, useEffect, useRef, useState } from "react";
import { recognitionConstructor, type Recognition } from "../lib/speech";

export type MicState = "idle" | "listening" | "unsupported" | "denied";

export function useSpeechRecognition(lang: string, onFinal: (text: string) => void) {
  const [state, setState] = useState<MicState>(() => (recognitionConstructor() ? "idle" : "unsupported"));
  const [interim, setInterim] = useState("");
  const recognitionRef = useRef<Recognition | null>(null);
  const onFinalRef = useRef(onFinal);

  useEffect(() => {
    onFinalRef.current = onFinal;
  }, [onFinal]);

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
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    let finalText = "";
    recognition.onresult = (event) => {
      let pending = "";
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index];
        if (result.isFinal) finalText += result[0].transcript;
        else pending += result[0].transcript;
      }
      setInterim(`${finalText}${pending}`);
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") setState("denied");
    };
    recognition.onend = () => {
      recognitionRef.current = null;
      setInterim("");
      setState((current) => (current === "listening" ? "idle" : current));
      const text = finalText.trim();
      if (text) onFinalRef.current(text);
    };
    recognitionRef.current = recognition;
    setInterim("");
    setState("listening");
    try {
      recognition.start();
    } catch {
      recognitionRef.current = null;
      setState("idle");
    }
  }, [lang]);

  useEffect(() => () => recognitionRef.current?.abort(), []);

  return { state, interim, start, stop };
}
