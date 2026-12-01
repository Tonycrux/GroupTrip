import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useApp } from "../state/AppState";
import { useReview } from "../hooks/useReview";
import DestinationPhoto from "../components/DestinationPhoto";
import GroupSummary from "../components/GroupSummary";
import ReviewProgress from "../components/ReviewProgress";
import { Avatar, bandColor } from "../components/ui";
import { dateLabel } from "./People";
import type { RankingStrategy, ReviewResults } from "../types";

const STRATEGIES: { value: RankingStrategy; label: string; note: string }[] = [
  {
    value: "balanced",
    label: "Balance everyone",
    note: "Balances the average fit with the least satisfied traveller.",
  },
  {
    value: "average",
    label: "Highest average fit",
    note: "Maximises the group’s average score.",
  },
  {
    value: "maximin",
    label: "Support the lowest fit",
    note: "Prioritises the least satisfied traveller.",
  },
  {
    value: "avoid_dislikes",
    label: "Avoid dislikes",
    note: "Reduces the influence of strongly disliked options.",
  },
  {
    value: "complementary",
    label: "Satisfy the most people",
    note: "Favours options that satisfy more travellers.",
  },
];
export default function Results({
  onPick,
}: {
  onPick: (name: string) => void;
}) {
  const { bundle, tripId, strategy, setStrategy, conflict } = useApp();
  const { status, error: statusError } = useReview();
  const [data, setData] = useState<ReviewResults | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setData(null);
    if (status?.complete && tripId)
      api
        .reviewResults(tripId)
        .then((d) => {
          if (active) {
            setData(d);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [status, tripId, strategy]);
  if (!bundle) return null;
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">03 / GROUP RESULTS</p>
          <h1>A place you can agree on.</h1>
          <p className="sub">
            Everyone’s preferences. Everyone’s feedback. One shared shortlist.
          </p>
        </div>
        <Link className="btn" to="../plan">
          Open trip plan →
        </Link>
      </div>
      {(error || statusError) && (
        <div className="feedback error" role="alert">
          {error || statusError}
        </div>
      )}
      {!status ? (
        !statusError && <p role="status">Checking the group’s feedback…</p>
      ) : !status.complete ? (
        <div className="welcome-panel">
          <span className="welcome-icon" aria-hidden="true">
            ♡
          </span>
          <h2>Everyone gets a say.</h2>
          <p>
            {status.stale
              ? "Trip details changed. Start a fresh destination review."
              : "Complete everyone’s trip details and destination cards to unlock group results."}
          </p>
          {status.round_id && !status.stale && (
            <ReviewProgress status={status} />
          )}
          <Link className="btn go" to="../compare">
            Continue reviewing →
          </Link>
        </div>
      ) : (
        <>
          <div className="results-toolbar">
            <div className="common-date-chip">
              <span aria-hidden="true">◷</span>
              <div>
                <small>Shared availability</small>
                <strong>
                  {status.common_windows[0] &&
                    `${dateLabel(status.common_windows[0].start)} – ${dateLabel(status.common_windows[0].end)}`}
                </strong>
              </div>
            </div>
            <label>
              Choose how to balance the group
              <select
                value={strategy}
                onChange={(e) =>
                  void setStrategy(e.target.value as RankingStrategy)
                }
              >
                {STRATEGIES.map((s) => (
                  <option value={s.value} key={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="hint strategy-note">
            {STRATEGIES.find((s) => s.value === strategy)?.note} Scores guide
            discussion; each person still approves the choice. Costs are USD
            estimates for a 3-day stay, excluding flights.
          </p>
          <GroupSummary
            refreshKey={status.progress.map((p) => p.reviewed).join(",") + `:${status.round_id}`}
          />
          {!data ? (
            !error && <p role="status">Updating your shortlist…</p>
          ) : (
            <div className="destination-grid results-grid">
              {data.recommendations.map((r, i) => {
                const d = r.destination;
                const feedback = data.feedback.filter(
                  (f) => f.destination_id === d.id,
                );
                const likes = feedback.filter(
                  (f) => f.value === "interested",
                ).length;
                const selected = bundle.trip.selected_destination_id === d.id;
                return (
                  <article
                    className={`destination-card result-card${selected ? " is-selected" : ""}`}
                    key={d.id}
                  >
                    <div className="photo-wrap">
                      <button
                        className="photo-button"
                        aria-label={`View ${d.name} details`}
                        onClick={() => onPick(d.name)}
                      >
                        <DestinationPhoto destination={d} eager={i < 3} />
                      </button>
                      <span className="photo-badge">
                        {selected
                          ? "✓ Group choice"
                          : i === 0
                            ? "Top group match"
                            : `Match ${i + 1}`}
                      </span>
                      <span className="score-badge">
                        <strong>{Math.round(r.group_score)}</strong>
                        <small>group fit / 100</small>
                      </span>
                    </div>
                    <div className="destination-content">
                      <div className="destination-title">
                        <div>
                          <h2>{d.name}</h2>
                          <p>{d.country}</p>
                        </div>
                        <span className="price">
                          ${Math.round(d.est_cost)}
                          <small>est. / person</small>
                        </span>
                      </div>
                      <div className="destination-tags">
                        <span>{d.climate}</span>
                        <span>
                          ♡ {likes} of {bundle.members.length} liked
                        </span>
                        {conflict && r.conflicts.length > 0 && (
                          <span className="tradeoff-tag">
                            {r.conflicts.length} trade-off
                            {r.conflicts.length > 1 ? "s" : ""}
                          </span>
                        )}
                      </div>
                      {conflict && (
                        <div className="compact-fits">
                          {r.member_scores.map((s) => (
                            <div key={s.member_id}>
                              <Avatar
                                member={bundle.members.find(
                                  (m) => m.id === s.member_id,
                                )}
                              />
                              <span>{s.member_name}</span>
                              <strong style={{ color: bandColor(s.score) }}>
                                {Math.round(s.score)}
                              </strong>
                            </div>
                          ))}
                        </div>
                      )}
                      {feedback.some((f) => f.comment) && (
                        <details className="group-comments">
                          <summary>
                            Read group comments (
                            {feedback.filter((f) => f.comment).length})
                          </summary>
                          {feedback
                            .filter((f) => f.comment)
                            .map((f) => (
                              <p key={f.member_id}>
                                <strong>
                                  {
                                    bundle.members.find(
                                      (m) => m.id === f.member_id,
                                    )?.name
                                  }
                                </strong>{" "}
                                {f.comment}
                              </p>
                            ))}
                        </details>
                      )}
                      <button
                        className="btn go full"
                        onClick={() => onPick(d.name)}
                      >
                        View details{conflict ? " & why" : ""} →
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </>
  );
}
