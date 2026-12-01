from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.db import get_session
from app.deps import acting_member_id
from app.engine.aggregation import strategy_label
from app.enums import RankingStrategy, Source
from app.llm.chat import answer as chat_answer
from app.llm.explain import build_input, explain
from app.llm.parse import ParsedCondition, parse_conditions, profile_updates
from app.llm.review import VOTE, summarize_review
from app.models import Activity, Condition, Destination, Member
from app.routers.profile import _upsert_field, get_profile_fields, to_profile_read
from app.routers.recommendations import _trip_or_404, score_destinations
from app.routers.review import context as review_context, require_complete

router = APIRouter(prefix="/llm", tags=["llm"])


@router.get("/trips/{trip_id}/recommendations/{destination_id}/explanation")
async def llm_explanation(
    trip_id: int,
    destination_id: int,
    strategy: RankingStrategy | None = Query(default=None),
    session: Session = Depends(get_session),
):
    trip = _trip_or_404(session, trip_id)
    chosen = strategy or RankingStrategy(trip.ranking_strategy)
    everything = score_destinations(session, trip, chosen)
    sd = next((s for s in everything if s.destination.id == destination_id), None)
    if sd is None:
        raise HTTPException(status_code=404, detail="destination not found")

    names = {s.member_id: s.member_name for s in sd.member_scores}
    inp = build_input(sd.destination, sd.member_scores, sd.conflicts,
                      sd.group_score, strategy_label(chosen), names)
    others = [s.destination.name for s in everything if s.destination.id != destination_id]
    return await explain(inp, others)


class ParseIn(BaseModel):
    text: str = Field(min_length=3, max_length=300)


@router.post("/conditions/parse")          # proposes only, saves nothing
async def parse(body: ParseIn):
    return {"conditions": [c.model_dump() for c in await parse_conditions(body.text)]}


@router.post("/trips/{trip_id}/members/{member_id}/conditions/accept")
def accept(
    trip_id: int,
    member_id: int,
    body: list[ParsedCondition],
    acting: int = Depends(acting_member_id),
    session: Session = Depends(get_session),
):
    _trip_or_404(session, trip_id)
    if session.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="member not found")
    if acting != member_id:
        raise HTTPException(status_code=403, detail="only the owner can accept their conditions")

    current = to_profile_read(member_id, get_profile_fields(session, member_id))
    created = []
    for c in body:
        cond = Condition(
            trip_id=trip_id, member_id=member_id, text=c.text, type=c.type,
            status=c.status, source=Source.explicit.value,
            confirmed_by_owner_at=datetime.now(timezone.utc),
        )
        session.add(cond)
        created.append(cond)
        for key, value in profile_updates(c, current).items():
            _upsert_field(session, member_id, key, value, Source.explicit.value, None)
    session.commit()
    for cond in created:
        session.refresh(cond)
    return [{"id": c.id, "text": c.text, "type": c.type, "status": c.status} for c in created]


@router.get("/trips/{trip_id}/review/summary")
async def review_summary(trip_id: int, session: Session = Depends(get_session)):
    current, responses = require_complete(session, _trip_or_404(session, trip_id))
    members = {m.id: m.name for m in
               session.exec(select(Member).where(Member.trip_id == trip_id)).all()}
    dests = {d.id: d.name for d in session.exec(select(Destination)).all()}
    rows = [{"member_id": r.member_id, "member": members[r.member_id],
             "destination": dests[r.destination_id], "vote": VOTE.get(r.value, "skip"),
             "comment": r.comment.strip()} for r in responses if r.member_id in members]
    ids = current.candidate_ids
    return await summarize_review(rows, [dests[i] for i in ids],
                                  [n for i, n in dests.items() if i not in ids])


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)


class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    destination_id: int | None = None
    conflict_aware: bool = False
    strategy: RankingStrategy | None = None


PLAIN = "This version of the app does not show how each person's preferences compare."
PRIVATE = "Scores stay private until everyone has reviewed the destination cards."


def _group_facts(session: Session, trip, body: ChatIn) -> dict:
    if not body.conflict_aware:
        return {"available": False, "why": PLAIN}
    ctx = review_context(session, trip)
    current, complete = ctx[4], ctx[-1]
    if not complete:
        return {"available": False, "why": PRIVATE}
    chosen = body.strategy or RankingStrategy(trip.ranking_strategy)
    members = list(session.exec(select(Member).where(Member.trip_id == trip.id)).all())
    fixed: dict[int, list[str]] = {}
    for c in session.exec(select(Condition).where(Condition.trip_id == trip.id)).all():
        if c.status == "fixed":
            fixed.setdefault(c.member_id, []).append(c.text)
    limits = {}
    for m in members:
        p = to_profile_read(m.id, get_profile_fields(session, m.id))
        limits[m.id] = {k: v for k, v in {
            "budget_max_usd": p.budget_max, "travel_time_max_hours": p.travel_time_max_hours,
            "wants_climates": p.climates, "wants_activities": p.activities,
            "likes": p.likes, "dislikes": p.dislikes, "fixed_limits": fixed.get(m.id, []),
        }.items() if v not in (None, [], "")}
    shortlist = set(current.candidate_ids)
    ranked = [sd for sd in score_destinations(session, trip, chosen) if sd.destination.id in shortlist]
    return {"available": True, "ranked": ranked,
            "rule": strategy_label(chosen), "names": {m.id: m.name for m in members}, "limits": limits}


@router.post("/trips/{trip_id}/chat")
async def chat(trip_id: int, body: ChatIn, x_member_id: Optional[int] = Header(default=None),
               session: Session = Depends(get_session)):
    trip = _trip_or_404(session, trip_id)
    member = session.get(Member, x_member_id) if x_member_id else None
    origin = None
    if member is not None and member.trip_id == trip_id:
        origin = to_profile_read(member.id, get_profile_fields(session, member.id)).origin
    destinations = list(session.exec(select(Destination).order_by(Destination.id)).all())

    def activities_for(dest_id: int):
        return list(session.exec(select(Activity).where(Activity.destination_id == dest_id)).all())

    return await chat_answer(
        body.message.strip(), [t.model_dump() for t in body.history], destinations, activities_for,
        origin, trip.days, open_id=body.destination_id, selected_id=trip.selected_destination_id,
        group=_group_facts(session, trip, body))
