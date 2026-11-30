import { useState } from "react";

import { useApp } from "../state/AppState";
import type { Review } from "../state/useReview";
import type { Destination, RatingValue } from "../types";

const VOTES: { value: RatingValue; label: string }[] = [
  { value: "interested", label: "Like" },
  { value: "not_interested", label: "Dislike" },
  { value: "skipped", label: "Skip" },
];

export function ReviewInvite({ review }: { review: Review }) {
  const { bundle } = useApp();
  const [busy, setBusy] = useState(false);
  if (!bundle || bundle.members.length < 2) return null;
  return (
    <div className="banner banner-info" style={{ marginBottom: 14 }}>
      <div>
        <strong>Start with private reactions?</strong> Everyone likes, dislikes or comments on a shortlist
        before any group scores are shown.
      </div>
      <button
        type="button"
        className="btn sm go"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          await review.start();
          setBusy(false);
        }}
      >
        Start review round
      </button>
      {review.error && <div className="hint">{review.error}</div>}
    </div>
  );
}

export default function ReviewRound({ review }: { review: Review }) {
  const { bundle, recs, actorId, actor, rateDestination, reload } = useApp();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<number | null>(null);
  const [confirming, setConfirming] = useState(false);

  const state = review.state;
  if (!bundle || !state) return null;

  const cards = state.destination_ids
    .map((id) => recs.find((r) => r.destination.id === id)?.destination)
    .filter((d): d is Destination => Boolean(d));
  const mine = (id: number) =>
    bundle.ratings.find((r) => r.member_id === actorId && r.destination_id === id);
  const draftKey = (id: number) => `${actorId}:${id}`;
  const me = state.progress.find((p) => p.member_id === actorId);
  const unfinished = state.progress.filter((p) => p.rated < p.total).length;

  const submit = async (id: number, value: RatingValue) => {
    const text = (drafts[draftKey(id)] ?? mine(id)?.reason ?? "").trim();
    setSaving(id);
    await rateDestination(id, value, text || undefined);
    await review.refresh();
    setSaving(null);
  };

  return (
    <>
      <div className="toolbar">
        <div>
          <h1 className="h1">Your first reactions</h1>
          <div className="sub">
            A shortlist of strong matches, chosen to cover different kinds of trips. Rate privately. Nobody sees scores or other people's answers until the round closes.
          </div>
        </div>
      </div>

      <div className="card review-foot" style={{ marginBottom: 14 }}>
        {state.progress.map((p) => (
          <span key={p.member_id} className={`chip ${p.rated >= p.total ? "good" : "ghost"}`}>
            {p.name} {p.rated}/{p.total}
          </span>
        ))}
      </div>

      <div className="review-grid">
        {cards.map((d) => {
          const rating = mine(d.id);
          const text = drafts[draftKey(d.id)] ?? rating?.reason ?? "";
          const changed = rating && text.trim() !== (rating.reason ?? "").trim();
          return (
            <div className="card review-card" key={d.id}>
              {d.image_url && <img className="review-img" src={d.image_url} alt="" loading="lazy" />}
              <div className="review-body">
                <div>
                  <span className="nm">{d.name}</span> <span className="hint">{d.country}</span>
                </div>
                <div className="meta">
                  <span>{d.climate}</span>
                  <span>·</span>
                  <span className="n">about ${Math.round(d.est_cost)}</span>
                  <span>·</span>
                  <span className="n">{d.travel_time_hours}h flight</span>
                </div>
                <div className="chipset">
                  {d.activities.slice(0, 5).map((a) => (
                    <span key={a} className="chip ghost">{a}</span>
                  ))}
                </div>
                <textarea
                  className="review-note"
                  rows={2}
                  maxLength={300}
                  value={text}
                  placeholder="Why? (optional) e.g. too far, or only if under $800"
                  aria-label={`Comment on ${d.name}`}
                  onChange={(e) => setDrafts({ ...drafts, [draftKey(d.id)]: e.target.value })}
                />
                <div className="chipset">
                  {VOTES.map((v) => (
                    <button
                      key={v.value}
                      type="button"
                      className={`btn sm${rating?.value === v.value ? (v.value === "not_interested" ? " stop" : " go") : ""}`}
                      aria-pressed={rating?.value === v.value}
                      disabled={saving === d.id}
                      onClick={() => void submit(d.id, v.value)}
                    >
                      {v.label}
                    </button>
                  ))}
                  {changed && rating && (
                    <button type="button" className="btn sm" onClick={() => void submit(d.id, rating.value)}>
                      Save comment
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="card review-foot">
        <span>
          {me && me.rated >= me.total
            ? `You've answered everything. Waiting for ${unfinished} other${unfinished === 1 ? "" : "s"}.`
            : `${me?.rated ?? 0} of ${state.destination_ids.length} answered.`}
        </span>
        {actor?.is_owner ? (
          confirming ? (
            <>
              <span className="hint">{unfinished} member(s) haven't finished. Reveal anyway?</span>
              <button
                type="button"
                className="btn sm go"
                onClick={async () => {
                  await review.close();
                  await reload();
                  setConfirming(false);
                }}
              >
                Reveal now
              </button>
              <button type="button" className="btn sm" onClick={() => setConfirming(false)}>
                Keep waiting
              </button>
            </>
          ) : (
            <button type="button" className="btn sm" onClick={() => setConfirming(true)}>
              Close round and reveal
            </button>
          )
        ) : (
          <span className="hint">Only the trip owner can close the round early.</span>
        )}
        {review.error && <span className="hint">{review.error}</span>}
      </div>
    </>
  );
}