import { useEffect, useState } from "react";
import { fetchUnderstandingStatus } from "../lib/api";

export function useLlmAvailable(): boolean {
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetchUnderstandingStatus(controller.signal)
      .then((status) => setAvailable(status.llm_available))
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  return available;
}
