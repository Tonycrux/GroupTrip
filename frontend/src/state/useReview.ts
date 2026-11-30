import { useCallback, useEffect, useState } from "react";

import { api } from "../api/client";
import type { ReviewState } from "../api/client";

export function useReview(tripId: number | null, enabled: boolean) {
  const [state, setState] = useState<ReviewState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (tripId === null || !enabled) return;
    try {
      setState(await api.reviewStatus(tripId));
    } catch {
      /* the round is optional; keep what we had */
    }
  }, [tripId, enabled]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // While the round is open, poll so progress from other browsers shows up.
  const active = enabled && state?.started === true && !state.revealed;
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(() => void refresh(), 5000);
    return () => window.clearInterval(t);
  }, [active, refresh]);

  const act = useCallback(
    async (call: (id: number) => Promise<ReviewState>) => {
      if (tripId === null) return;
      try {
        setError(null);
        setState(await call(tripId));
      } catch (e) {
        setError(e instanceof Error ? e.message : "Something went wrong");
      }
    },
    [tripId],
  );

  return {
    state: enabled ? state : null,
    error,
    refresh,
    start: () => act(api.reviewStart),
    close: () => act(api.reviewClose),
    reset: () => act(api.reviewReset),
  };
}

export type Review = ReturnType<typeof useReview>;