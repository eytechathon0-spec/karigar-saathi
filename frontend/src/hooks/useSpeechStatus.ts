import { useCallback, useEffect, useState } from "react";
import { fetchSpeechStatus } from "../lib/api";
import type { SpeechStatus } from "../lib/types";

export function useSpeechStatus() {
  const [status, setStatus] = useState<SpeechStatus | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchSpeechStatus(controller.signal)
      .then(setStatus)
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  const markUnavailable = useCallback(() => {
    setStatus((current) => (current ? { ...current, available: false } : current));
  }, []);

  return { status, markUnavailable };
}
