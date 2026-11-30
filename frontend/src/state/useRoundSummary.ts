import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { ReviewSummary } from "../api/client";

export function useRoundSummary(tripId: number | null, revealed: boolean) {
  const [data, setData] = useState<ReviewSummary | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!revealed || tripId === null) {
      setData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    api
      .llmReviewSummary(tripId)
      .then((d) => !cancelled && setData(d))
      .catch(() => !cancelled && setData(null))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [revealed, tripId]);

  return { data, loading };
}