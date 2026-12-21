import { useCallback, useEffect, useState } from "react";
import { fetchSpeechStatus } from "../lib/api";
import type { SpeechStatus } from "../lib/types";
import { setPreferWav } from "../lib/wav";

export function useSpeechStatus() {
  const [status, setStatus] = useState<SpeechStatus | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchSpeechStatus(controller.signal)
      .then((value) => {
        setPreferWav(Boolean(value.available && value.provider?.includes("bhashini")));
        setStatus(value);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  const markUnavailable = useCallback(() => {
    setStatus((current) => (current ? { ...current, available: false } : current));
  }, []);

  return { status, markUnavailable };
}
