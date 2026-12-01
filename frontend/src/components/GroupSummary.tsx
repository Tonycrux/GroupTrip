import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { ReviewSummary } from "../api/client";
import { useApp } from "../state/AppState";
import { Chip } from "./ui";

export default function GroupSummary({ refreshKey }: { refreshKey: string }) {
  const { tripId, actorId, reload } = useApp();
  const [data, setData] = useState<ReviewSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (tripId === null) return;
    let active = true;
    setLoading(true);
    api
      .llmReviewSummary(tripId)
      .then((d) => active && setData(d))
      .catch(() => active && setData(null))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [tripId, refreshKey]);

  const likes = data?.tallies.reduce((n, t) => n + t.likes, 0) ?? 0;
  const dislikes = data?.tallies.reduce((n, t) => n + t.dislikes, 0) ?? 0;
  const hasComments = (data?.comments.length ?? 0) > 0;
  const line = loading
    ? "Reading the group’s comments…"
    : hasComments && data
      ? data.headline
      : `${likes} likes and ${dislikes} dislikes across the shortlist.`;

  const makeLimit = async (i: number) => {
    const c = data?.comments[i];
    if (!c?.limit || tripId === null || actorId === null) return;
    try {
      setError(null);
      await api.llmAcceptConditions(tripId, actorId, [c.limit]);
      setSaved(new Set(saved).add(i));
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save that limit");
    }
  };

  return (
    <section className="pulse" aria-label="What the group said">
      <div className="pulse-head">
        <span className="pulse-dot" aria-hidden="true" />
        <span className="pulse-text">
          <b>What your group said · </b>
          {line}
        </span>
        {data && hasComments && (
          <Chip tone={data.source === "llm" ? "good" : "mid"}>
            {data.source === "llm" ? "AI summary" : "Standard summary"}
          </Chip>
        )}
        {hasComments && (
          <button type="button" className="btn sm" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Hide details" : "Details"}
          </button>
        )}
      </div>

      {open && data && (
        <div className="pulse-body">
          {data.themes.map((t) => (
            <p key={t.theme}>
              {t.theme} <span className="hint">({t.members.join(", ")})</span>
            </p>
          ))}
          {data.comments.map((c, i) => (
            <p key={i}>
              <b>{c.member}</b> on {c.destination}: “{c.comment}”{" "}
              <Chip>{c.reason.replace("_", " ")}</Chip>{" "}
              {c.limit &&
                c.member_id === actorId &&
                (saved.has(i) ? (
                  <Chip tone="good">Saved as a limit</Chip>
                ) : (
                  <button type="button" className="btn sm" onClick={() => void makeLimit(i)}>
                    Make this a limit: {c.limit.text} ({c.limit.status})
                  </button>
                ))}
            </p>
          ))}
          {error && (
            <p className="hint hint-bad" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
