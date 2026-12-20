import { useEffect, useState } from "react";
import { fetchCatalog } from "../lib/api";

export function useStates(): string[] {
  const [states, setStates] = useState<string[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    fetchCatalog(controller.signal)
      .then((catalog) => setStates(catalog.states))
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  return states;
}
