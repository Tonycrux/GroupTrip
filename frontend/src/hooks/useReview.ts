import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useApp } from "../state/AppState";
import type { ReviewStatus } from "../types";

export function useReview() {
  const { tripId, actorId, bundle } = useApp();
  const [status, setStatus] = useState<ReviewStatus | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const previousActor = useRef(actorId);
  useEffect(() => {
    let active = true;
    if (previousActor.current !== actorId) setStatus(null);
    previousActor.current = actorId;
    if (tripId)
      api
        .reviewStatus(tripId, actorId)
        .then((s) => {
          if (active) {
            setStatus(s);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [tripId, actorId, bundle, version]);
  return { status, error, refresh: () => setVersion((v) => v + 1) };
}
