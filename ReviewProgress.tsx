import { useApp } from "../state/AppState";
import { Avatar } from "./ui";
import type { ReviewStatus } from "../types";

export default function ReviewProgress({ status }: { status: ReviewStatus }) {
  const { bundle, actorId, setActorId } = useApp();
  return (
    <div className="review-members" aria-label="Group review progress">
      {status.progress.map((p) => (
        <button
          type="button"
          key={p.member_id}
          className={`member-pill${p.member_id === actorId ? " selected" : ""}`}
          onClick={() => setActorId(p.member_id)}
          aria-pressed={p.member_id === actorId}
        >
          <Avatar member={bundle?.members.find((m) => m.id === p.member_id)} />
          <span>
            <strong>{p.name}</strong>
            <small>
              {p.total && p.reviewed === p.total
                ? "✓ Reviewed"
                : `${p.reviewed} / ${p.total} reviewed`}
            </small>
          </span>
        </button>
      ))}
    </div>
  );
}
