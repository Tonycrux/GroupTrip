import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useApp } from "../state/AppState";
import { useReview } from "../hooks/useReview";
import DestinationPhoto from "../components/DestinationPhoto";
import ReviewProgress from "../components/ReviewProgress";
import type { Destination, RatingValue, ReviewResponse } from "../types";

function ReviewCard({
  destination,
  response,
  index,
  onSave,
}: {
  destination: Destination;
  response?: ReviewResponse;
  index: number;
  onSave: (value: RatingValue, comment: string) => Promise<void>;
}) {
  const [comment, setComment] = useState(response?.comment ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const submit = async (value: RatingValue) => {
    setSaving(true);
    setError("");
    try {
      await onSave(value, comment);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <article className={`destination-card${response ? " reviewed" : ""}`}>
      <div className="photo-wrap">
        <DestinationPhoto destination={destination} eager={index < 3} />
        <span className="photo-badge">
          {response ? "✓ Reviewed" : `Explore ${index + 1}`}
        </span>
      </div>
      <div className="destination-content">
        <div className="destination-title">
          <div>
            <h2>{destination.name}</h2>
            <p>{destination.country}</p>
          </div>
          <span className="price">
            ${Math.round(destination.est_cost)}
            <small>est. / person</small>
          </span>
        </div>
        <div className="destination-tags">
          <span>{destination.climate}</span>
          {destination.activities.slice(0, 2).map((a) => (
            <span key={a}>{a}</span>
          ))}
        </div>
        <div
          className="reaction-row"
          role="group"
          aria-label={`Your opinion of ${destination.name}`}
        >
          <button
            className={`reaction like${response?.value === "interested" ? " active" : ""}`}
            aria-pressed={response?.value === "interested"}
            disabled={saving}
            onClick={() => void submit("interested")}
          >
            <span aria-hidden="true">♡</span>Like
          </button>
          <button
            className={`reaction dislike${response?.value === "not_interested" ? " active" : ""}`}
            aria-pressed={response?.value === "not_interested"}
            disabled={saving}
            onClick={() => void submit("not_interested")}
          >
            <span aria-hidden="true">×</span>Not for me
          </button>
          <button
            className={`reaction${response?.value === "skipped" ? " active" : ""}`}
            aria-pressed={response?.value === "skipped"}
            disabled={saving}
            onClick={() => void submit("skipped")}
          >
            Neutral
          </button>
        </div>
        <details className="comment-disclosure">
          <summary>
            {response?.comment ? "Edit your comment" : "＋ Add a comment"}
          </summary>
          <label className="sr" htmlFor={`comment-${destination.id}`}>
            Comment on {destination.name}
          </label>
          <textarea
            id={`comment-${destination.id}`}
            value={comment}
            maxLength={1000}
            onChange={(e) => setComment(e.target.value)}
            placeholder="What would make this trip work for you?"
            rows={2}
          />
          <button
            className="btn sm"
            disabled={saving || !comment.trim()}
            onClick={() => void submit(response?.value ?? "skipped")}
          >
            {saving ? "Saving…" : "Save comment"}
          </button>
        </details>
        {response?.comment && (
          <p className="saved-comment">“{response.comment}”</p>
        )}
        {error && (
          <p role="alert" className="card-error">
            {error}
          </p>
        )}
      </div>
    </article>
  );
}

export default function Compare() {
  const { bundle, actorId, actor, tripId, reload } = useApp();
  const { status, error: loadError, refresh } = useReview();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!bundle) return null;
  const start = async () => {
    if (!tripId) return;
    setBusy(true);
    setError("");
    try {
      await api.startReview(tripId);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const mine = status?.progress.find((p) => p.member_id === actorId);
  const done = mine && mine.total > 0 && mine.reviewed === mine.total;
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">02 / EXPLORE</p>
          <h1>Where would you love to go?</h1>
          <p className="sub">
            {actor ? `${actor.name}, ` : ""}pick what you like. Your group’s
            results come next.
          </p>
        </div>
        {status?.round_id && !status.stale && (
          <div className="personal-progress">
            <strong>
              {mine?.reviewed ?? 0}
              <span> / {mine?.total ?? 0}</span>
            </strong>
            <span>cards reviewed</span>
          </div>
        )}
      </div>
      {(error || loadError) && (
        <div className="feedback error" role="alert">
          {error || loadError}
        </div>
      )}
      {!status ? (
        !loadError && <p role="status">Getting your destinations ready…</p>
      ) : !status.profiles_ready ? (
        <div className="welcome-panel">
          <span className="welcome-icon" aria-hidden="true">
            ◷
          </span>
          <h2>Let’s find your common ground first.</h2>
          <p>
            {status.missing_members.length
              ? `Trip details needed: ${status.missing_members.join(", ")}.`
              : `Your available dates don’t overlap for a ${bundle.trip.days}-day trip.`}
          </p>
          <Link className="btn go" to="../people">
            Complete trip details →
          </Link>
        </div>
      ) : !status.round_id || status.stale ? (
        <div className="welcome-panel explore-welcome">
          <span className="welcome-icon" aria-hidden="true">
            ✈
          </span>
          <h2>
            {status.stale
              ? "New preferences, fresh possibilities."
              : "A few places. Everyone’s opinion."}
          </h2>
          <p>
            Explore up to five top matches, ordered for each traveller. Like,
            pass or leave a comment.
          </p>
          <button
            className="btn go"
            disabled={busy}
            onClick={() => void start()}
          >
            {busy
              ? "Finding matches…"
              : status.stale
                ? "Start a fresh review"
                : "Show our destination cards →"}
          </button>
        </div>
      ) : (
        <>
          <ReviewProgress status={status} />
          <div className="explore-note">
            <span aria-hidden="true">✦</span>
            <span>
              Ordered for you from your group’s shared shortlist. Estimated
              costs are USD for a 3-day stay, excluding flights.
            </span>
          </div>
          <div className="destination-grid">
            {status.cards.map((d, i) => (
              <ReviewCard
                key={`${status.round_id}-${actorId}-${d.id}`}
                destination={d}
                index={i}
                response={status.responses.find(
                  (r) => r.destination_id === d.id,
                )}
                onSave={async (value, comment) => {
                  await api.reviewResponse(
                    tripId!,
                    actorId!,
                    d.id,
                    value,
                    comment,
                  );
                  await reload();
                  refresh();
                }}
              />
            ))}
          </div>
          <div className="next-bar">
            <div>
              <strong>
                {status.complete
                  ? "Everyone’s had a say."
                  : done
                    ? "You’re all set."
                    : "A little feedback goes a long way."}
              </strong>
              <p>
                {status.complete
                  ? "Your group shortlist now includes everyone’s feedback."
                  : done
                    ? "Choose another traveller above to continue the shared-device demo."
                    : "Like, pass, choose neutral or save a comment on each card."}
              </p>
            </div>
            {status.complete ? (
              <Link className="btn go" to="../results">
                See group results →
              </Link>
            ) : (
              <button className="btn" disabled>
                Waiting for everyone
              </button>
            )}
          </div>
        </>
      )}
    </>
  );
}
