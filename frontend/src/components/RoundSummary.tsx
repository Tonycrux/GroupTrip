import { useState } from "react";

import { api } from "../api/client";
import type { ReviewSummary } from "../api/client";
import { useApp } from "../state/AppState";
import type { Review } from "../state/useReview";

export default function RoundSummary({
  review,
  data,
  loading,
}: {
  review: Review;
  data: ReviewSummary | null;
  loading: boolean;
}) {
  const { tripId, actorId, actor, reload } = useApp();
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);

  if (!review.state?.revealed) return null;

  const likes = data?.tallies.reduce((n, t) => n + t.likes, 0) ?? 0;
  const dislikes = data?.tallies.reduce((n, t) => n + t.dislikes, 0) ?? 0;
  const hasComments = (data?.comments.length ?? 0) > 0;
  const line = loading
    ? "Reading the group's comments…"
    : hasComments && data
      ? data.headline
      : `${likes} likes and ${dislikes} dislikes from the private round.`;

  const makeLimit = async (i: number) => {
    const c = data?.comments[i];
    if (!c?.limit || tripId === null || actorId === null) return;
    try {
      setError(null);
      await api.llmAcceptConditions(tripId, actorId, [c.limit]);
      setDone(new Set(done).add(i));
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
          <span className={`chip ${data.source === "llm" ? "good" : "mid"}`}>
            {data.source === "llm" ? "AI-written, checked" : "Standard summary"}
          </span>
        )}
        <button type="button" className="btn sm" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide details" : "Details"}
        </button>
      </div>

      {open && (
        <div className="pulse-body">
          {!data && !loading && (
            <p className="hint">The summary isn't available right now, but you can still run the round again.</p>
          )}
          {data?.themes.map((t) => (
            <p key={t.theme}>
              {t.theme} <span className="hint">({t.members.join(", ")})</span>
            </p>
          ))}
          {data?.comments.map((c, i) => (
            <p key={i}>
              <b>{c.member}</b> on {c.destination}: &ldquo;{c.comment}&rdquo;{" "}
              <span className="chip ghost">{c.reason.replace("_", " ")}</span>
              {c.limit &&
                c.member_id === actorId &&
                (done.has(i) ? (
                  <span className="chip good">Saved as a limit</span>
                ) : (
                  <button type="button" className="btn sm" onClick={() => void makeLimit(i)}>
                    Make this a limit: {c.limit.text} ({c.limit.status})
                  </button>
                ))}
            </p>
          ))}
          {error && <p className="hint">{error}</p>}
          {actor?.is_owner ? (
            <button
              type="button"
              className="btn sm go"
              onClick={async () => {
                await review.reset();
                await review.start();
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            >
              Run the private round again
            </button>
          ) : (
            <p className="hint">Only the trip owner can run the round again.</p>
          )}
        </div>
      )}
    </section>
  );
}