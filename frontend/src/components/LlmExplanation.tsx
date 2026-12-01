import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { LlmExplanation as Result } from "../api/client";
import { Chip, Skeleton } from "./ui";

export default function LlmExplanation({
  tripId,
  destinationId,
  fallback,
  refreshKey,
}: {
  tripId: number;
  destinationId: number;
  fallback: string;
  refreshKey: string;
}) {
  const [data, setData] = useState<Result | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setFailed(false);
    api
      .llmExplanation(tripId, destinationId)
      .then((r) => {
        if (!cancelled) setData(r);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [tripId, destinationId, refreshKey]);

  if (!data && !failed) {
    return (
      <div className="note" aria-busy="true">
        <p className="hint" role="status">
          Writing an explanation…
        </p>
        <Skeleton w="85%" h={13} />
        <Skeleton w="65%" h={13} />
        <Skeleton w="72%" h={13} />
      </div>
    );
  }

  const ai = data?.source === "llm";
  return (
    <div className="note">
      <div className="llm-row">
        <Chip tone={ai ? "good" : "mid"}>{ai ? "AI summary" : "Standard summary"}</Chip>
      </div>
      {data ? (
        <>
          <p className="llm-line">
            <b>{data.headline}</b>
          </p>
          {data.per_member.map((p) => (
            <p className="llm-line" key={p.member}>
              <b>{p.member}:</b> {p.line}
            </p>
          ))}
        </>
      ) : (
        <p className="llm-line">{fallback}</p>
      )}
    </div>
  );
}
