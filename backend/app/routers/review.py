from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import JSON, Column
from sqlmodel import Field, Session, SQLModel, select

from app.db import get_session
from app.deps import acting_member_id
from app.engine.shortlist import diverse_shortlist
from app.enums import RankingStrategy
from app.models import Condition, Destination, Member, Rating
from app.routers.recommendations import _trip_or_404, score_destinations

router = APIRouter(tags=["review"])


class ReviewRound(SQLModel, table=True):
    trip_id: int = Field(primary_key=True, foreign_key="trip.id")
    destination_ids: list[int] = Field(default_factory=list, sa_column=Column(JSON))
    closed: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def review_status(session: Session, trip_id: int) -> dict:
    rnd = session.get(ReviewRound, trip_id)
    if rnd is None:
        return {"started": False, "closed": False, "revealed": False,
                "destination_ids": [], "progress": []}
    members = list(session.exec(select(Member).where(Member.trip_id == trip_id)).all())
    ids = list(rnd.destination_ids)
    done: dict[int, set[int]] = {}
    if members and ids:
        rows = session.exec(
            select(Rating)
            .where(Rating.member_id.in_([m.id for m in members]))
            .where(Rating.destination_id.in_(ids))
        ).all()
        for r in rows:
            done.setdefault(r.member_id, set()).add(r.destination_id)
    progress = [
        {"member_id": m.id, "name": m.name, "rated": len(done.get(m.id, set())), "total": len(ids)}
        for m in members
    ]
    all_done = bool(progress) and all(p["rated"] >= p["total"] for p in progress)
    return {"started": True, "closed": rnd.closed, "revealed": rnd.closed or all_done,
            "destination_ids": ids, "progress": progress}


def _require_owner(session: Session, trip_id: int, acting: int) -> None:
    m = session.get(Member, acting)
    if m is None or m.trip_id != trip_id or not m.is_owner:
        raise HTTPException(status_code=403, detail="only the trip owner can do this")


@router.get("/trips/{trip_id}/review")
def get_review(trip_id: int, session: Session = Depends(get_session)) -> dict:
    _trip_or_404(session, trip_id)
    return review_status(session, trip_id)

def _adjusted(s) -> float:
    """Group score, minus 8 for every member whose stated limit this destination exceeds."""
    over = sum(1 for m in s.member_scores if any("exceeds" in r for r in m.reasons))
    return s.group_score - 8 * over

@router.post("/trips/{trip_id}/review/start")
def start_review(
    trip_id: int,
    k: int = Query(default=6, ge=2, le=10),
    diverse: bool = Query(default=False),
    session: Session = Depends(get_session),
) -> dict:
    trip = _trip_or_404(session, trip_id)
    if session.get(ReviewRound, trip_id) is None:
        if session.exec(select(Member).where(Member.trip_id == trip_id)).first() is None:
            raise HTTPException(status_code=400, detail="add travellers first")
        ranked = score_destinations(session, trip, RankingStrategy(trip.ranking_strategy))
        open_ = [s for s in ranked if not s.vetoed_by]
        clean = [s for s in open_ if not any(m.hard_violations for m in s.member_scores)]
        pool = clean if len(clean) >= k else open_
        if diverse:
            picked = diverse_shortlist(
                [(s.destination, s.group_score) for s in pool[: k * 2]], k, lam=0.3
            )
        else:
            picked = [s.destination for s in pool[:k]]  # exactly the board's top k
        session.add(ReviewRound(trip_id=trip_id, destination_ids=[d.id for d in picked]))
        session.commit()
    return review_status(session, trip_id)


@router.post("/trips/{trip_id}/review/close")
def close_review(
    trip_id: int,
    acting: int = Depends(acting_member_id),
    session: Session = Depends(get_session),
) -> dict:
    _trip_or_404(session, trip_id)
    _require_owner(session, trip_id, acting)
    rnd = session.get(ReviewRound, trip_id)
    if rnd is not None:
        member_ids = [m.id for m in session.exec(select(Member).where(Member.trip_id == trip_id)).all()]
        if member_ids and rnd.destination_ids:
            old = session.exec(
                select(Rating)
                .where(Rating.member_id.in_(member_ids))
                .where(Rating.destination_id.in_(rnd.destination_ids))
            ).all()
            for r in old:
                session.delete(r)
        session.delete(rnd)
        session.commit()
    return review_status(session, trip_id)


@router.delete("/trips/{trip_id}/review")
def reset_review(
    trip_id: int,
    acting: int = Depends(acting_member_id),
    session: Session = Depends(get_session),
) -> dict:
    _trip_or_404(session, trip_id)
    _require_owner(session, trip_id, acting)
    rnd = session.get(ReviewRound, trip_id)
    if rnd is not None:
        session.delete(rnd)
        session.commit()
    return review_status(session, trip_id)


@router.get("/trips/{trip_id}/review/summary")
async def review_summary(trip_id: int, session: Session = Depends(get_session)):
    _trip_or_404(session, trip_id)
    status = review_status(session, trip_id)
    if not status["started"]:
        raise HTTPException(status_code=404, detail="no review round yet")
    if not status["revealed"]:
        raise HTTPException(status_code=409, detail="the round is still open")
    members = {m.id: m.name for m in
               session.exec(select(Member).where(Member.trip_id == trip_id)).all()}
    dests = {d.id: d.name for d in session.exec(select(Destination)).all()}
    ids = status["destination_ids"]
    ratings = session.exec(
        select(Rating).where(Rating.member_id.in_(list(members))).where(Rating.destination_id.in_(ids))
    ).all()
    rows = [{"member_id": r.member_id, "member": members[r.member_id],
             "destination": dests[r.destination_id], "vote": VOTE.get(r.value, "skip"),
             "comment": (r.reason or "").strip()} for r in ratings]
    return await summarize_review(rows, [dests[i] for i in ids],
                                  [n for i, n in dests.items() if i not in ids])