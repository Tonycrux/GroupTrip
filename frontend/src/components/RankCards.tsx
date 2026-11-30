import { Fragment, type ReactNode } from "react";

import type { ReviewSummary } from "../api/client";
import type { Member, Recommendation } from "../types";
import { Avatar, bandColor } from "./ui";

type Tally = ReviewSummary["tallies"][number];
const pick = (rs: string[]) => rs.find((x) => !/^(rated|interested)/.test(x)) ?? rs[0];

function reasonLine(r: Recommendation, members: Member[]): string {
  if (r.vetoed_by.length > 0) return "Vetoed by a member";
  const worst = [...r.member_scores].sort((a, b) => a.score - b.score)[0];
  if (!worst) return "";
  const name = members.find((m) => m.id === worst.member_id)?.name ?? worst.member_name;
  if (worst.hard_violations[0]) return `${name}'s limit is broken: ${worst.hard_violations[0]}`;
  if (worst.score >= 75 && !worst.reasons[0]) return "Works well for everyone";
  return pick(worst.reasons) ? `${name}: ${pick(worst.reasons)}` : `${name} is least served (${Math.round(worst.score)})`;
}

function Card({
  r, rank, members, hero, chosen, reviewed, tally, onPick,
}: {
  r: Recommendation; rank: number; members: Member[]; hero: boolean;
  chosen: boolean; reviewed: boolean; tally?: Tally; onPick: (name: string) => void;
}) {
  const d = r.destination;
  const vetoed = r.vetoed_by.length > 0;
  const worst = [...r.conflicts].sort((a, b) => b.severity - a.severity)[0];
  return (
    <article
      className={`rk-card${hero ? " rk-hero" : ""}${vetoed ? " rk-out" : ""}`}
      tabIndex={0}
      role="button"
      aria-label={`${d.name}, group score ${Math.round(r.group_score)}`}
      onClick={() => onPick(d.name)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onPick(d.name);
        }
      }}
    >
      <div className="rk-photo" style={d.image_url ? { backgroundImage: `url("${d.image_url}")` } : undefined}>
        <span className="rk-rank">{hero ? "Best match" : `#${rank}`}</span>
        <span className="rk-score" style={{ color: vetoed ? "var(--ink-3)" : bandColor(r.group_score) }}>
          {vetoed ? "—" : Math.round(r.group_score)}
        </span>
        <div className="rk-title">
          <div className="rk-name">{d.name}</div>
          <div className="rk-country">{d.country}</div>
        </div>
      </div>
      <div className="rk-body">
        <div className="rk-meta">
          <span>{d.climate}</span>
          <span>·</span>
          <span className="n">about ${Math.round(d.est_cost)}</span>
          <span>·</span>
          <span className="n">{d.travel_time_hours}h flight</span>
        </div>
        <div className="rk-reason">{reasonLine(r, members)}</div>
        <div className="rk-people">
          {members.map((m) => {
            const ms = r.member_scores.find((s) => s.member_id === m.id);
            if (!ms) return null;
            return (
              <span className="rk-person" key={m.id} title={`${m.name}: ${Math.round(ms.score)}`}>
                <Avatar member={m} size="sm" />
                <b className="n" style={{ color: bandColor(ms.score) }}>{Math.round(ms.score)}</b>
              </span>
            );
          })}
        </div>
        <div className="rk-tags">
          {chosen && <span className="chip chip-good">Chosen</span>}
          {tally && (tally.likes > 0 || tally.dislikes > 0) && (
            <span className="chip ghost">
              {tally.likes} like · {tally.dislikes} dislike
            </span>
          )}
          {reviewed && !tally && <span className="chip ghost">Reviewed</span>}
          {vetoed ? <span className="chip chip-bad">Vetoed</span>
            : worst ? <span className="chip chip-bad">{worst.kind.replace(/_/g, " ")}</span>
            : <span className="chip chip-good">No conflicts</span>}
        </div>
      </div>
    </article>
  );
}

export default function RankCards({
  recs, members, chosenId, reviewedIds, tallies = [], insight, onPick, limit = 9,
}: {
  recs: Recommendation[]; members: Member[]; chosenId: number | null;
  reviewedIds: number[]; tallies?: Tally[]; insight?: ReactNode;
  onPick: (name: string) => void; limit?: number;
}) {
  const shown = recs.slice(0, limit);
  if (shown.length === 0) return null;
  return (
    <div className="rk-grid">
      {shown.map((r, i) => (
        <Fragment key={r.destination.id}>
          <Card
            r={r}
            rank={i + 1}
            members={members}
            hero={i === 0}
            chosen={r.destination.id === chosenId}
            reviewed={reviewedIds.includes(r.destination.id)}
            tally={tallies.find((t) => t.destination === r.destination.name)}
            onPick={onPick}
          />
          {i === 0 && insight ? <div className="rk-insight">{insight}</div> : null}
        </Fragment>
      ))}
    </div>
  );
}