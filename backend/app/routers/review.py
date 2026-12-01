"""A frozen, shared shortlist; individual feedback precedes group results."""
import hashlib
import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.db import get_session
from app.deps import acting_member_id
from app.enums import RankingStrategy
from app.models import (Destination, DestinationReviewRound, DestinationReviewResponse,
                        Member, Rating, Trip)
from app.routers.profile import get_profile_fields, to_profile_read
from app.routers.recommendations import score_destinations, _to_schema, _trip_or_404
from app.schemas import DestinationRead, ReviewResponseCreate

router = APIRouter(tags=["destination review"])

SHORTLIST_SIZE = 6


def common_windows(windows_by_member):
    """Union each person's intervals, then intersect across people (inclusive)."""
    intersection = None
    for windows in windows_by_member:
        merged = []
        for start, end in sorted(windows):
            if merged and start <= merged[-1][1] + timedelta(days=1):
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        if intersection is None:
            intersection = merged
        else:
            intersection = [(max(a, c), min(b, d)) for a, b in intersection
                            for c, d in merged if max(a, c) <= min(b, d)]
    return intersection or []


def context(session, trip):
    members = list(session.exec(select(Member).where(Member.trip_id == trip.id).order_by(Member.id)).all())
    profiles = [to_profile_read(m.id, get_profile_fields(session, m.id)) for m in members]
    missing = [m.name for m, p in zip(members, profiles) if not (p.origin or "").strip() or not p.availability]
    windows = common_windows([
        [(date.fromisoformat(w['start']), date.fromisoformat(w['end']))
         for w in p.model_dump(mode="json")['availability']] for p in profiles
    ]) if members and not missing else []
    usable = [(a, b) for a, b in windows if (b - a).days + 1 >= trip.days]
    data = {"days": trip.days, "shortlist_size": SHORTLIST_SIZE, "members": [m.id for m in members],
            "profiles": [{k: v for k, v in p.model_dump(mode="json").items() if k != "fields"} for p in profiles]}
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    current = session.exec(select(DestinationReviewRound).where(DestinationReviewRound.trip_id == trip.id)
                           .order_by(DestinationReviewRound.id.desc())).first()
    responses = list(session.exec(select(DestinationReviewResponse)
                                 .where(DestinationReviewResponse.round_id == current.id)).all()) if current else []
    progress = [{"member_id": m.id, "name": m.name,
                 "reviewed": len([r for r in responses if r.member_id == m.id]),
                 "total": len(current.candidate_ids) if current else 0} for m in members]
    stale = bool(current and current.fingerprint != fingerprint)
    complete = bool(current and current.candidate_ids and members and not stale and usable
                    and all(p['reviewed'] == p['total'] for p in progress))
    return members, missing, usable, fingerprint, current, responses, progress, stale, complete


def status(session, trip, member_id=None):
    members, missing, usable, fingerprint, current, responses, progress, stale, complete = context(session, trip)
    ids = current.member_order.get(str(member_id), current.candidate_ids) if current else []
    destinations = {d.id: d for d in session.exec(select(Destination)).all()} if ids else {}
    return {
        "profiles_ready": bool(members and not missing and usable), "missing_members": missing,
        "common_windows": [{"start": a.isoformat(), "end": b.isoformat()} for a, b in usable],
        "round_id": current.id if current else None, "stale": stale, "complete": complete,
        "progress": progress,
        "cards": [DestinationRead.model_validate(destinations[i]) for i in ids if i in destinations],
        "responses": [{"destination_id": r.destination_id, "value": r.value, "comment": r.comment}
                      for r in responses if r.member_id == member_id],
    }


@router.get("/trips/{trip_id}/review")
def get_review(trip_id: int, member_id: int | None = Query(default=None), session: Session = Depends(get_session)):
    return status(session, _trip_or_404(session, trip_id), member_id)


@router.post("/trips/{trip_id}/review/start")
def start_review(trip_id: int, session: Session = Depends(get_session)):
    trip = _trip_or_404(session, trip_id)
    members, missing, usable, fingerprint, current, *_ = context(session, trip)
    if not members or missing:
        raise HTTPException(409, "Add a departure city and available dates for every traveller first.")
    if not usable:
        raise HTTPException(409, f"No shared date window fits this {trip.days}-day trip. Update availability or trip length.")
    # Repeated starts reuse a still-valid round.
    if current and current.fingerprint == fingerprint:
        return {"round_id": current.id}
    scored = score_destinations(session, trip, RankingStrategy(trip.ranking_strategy))
    candidates = [r for r in scored if not r.vetoed_by][:SHORTLIST_SIZE]
    if not candidates:
        raise HTTPException(409, "No destinations available. Review existing vetoes.")
    order = {str(m.id): [r.destination.id for r in sorted(candidates,
             key=lambda r: next(s.score for s in r.member_scores if s.member_id == m.id), reverse=True)] for m in members}
    round_ = DestinationReviewRound(trip_id=trip.id, candidate_ids=[r.destination.id for r in candidates],
                                   member_order=order, fingerprint=fingerprint)
    session.add(round_)
    session.commit()
    session.refresh(round_)
    return {"round_id": round_.id}


@router.post("/trips/{trip_id}/review/responses")
def respond(trip_id: int, payload: ReviewResponseCreate, actor: int = Depends(acting_member_id),
            session: Session = Depends(get_session)):
    trip = _trip_or_404(session, trip_id)
    member = session.get(Member, payload.member_id)
    if actor != payload.member_id or member is None or member.trip_id != trip_id:
        raise HTTPException(403, "Choose your own traveller profile before responding.")
    *_, current, responses, progress, stale, complete = context(session, trip)
    if not current or stale:
        raise HTTPException(409, "Trip details changed. Start a new review first.")
    if payload.destination_id not in current.candidate_ids:
        raise HTTPException(400, "This destination is not part of the current shortlist.")
    response = next((r for r in responses if r.member_id == actor and r.destination_id == payload.destination_id), None)
    if response is None:
        response = DestinationReviewResponse(round_id=current.id, member_id=actor,
                   destination_id=payload.destination_id, value=payload.value.value)
    response.value = payload.value.value
    response.comment = payload.comment.strip()
    # Persist the same feedback in the existing scoring engine. Comments are
    # human feedback, never silently interpreted as constraints by an LLM.
    rating = session.exec(select(Rating).where(Rating.member_id == actor,
                          Rating.destination_id == payload.destination_id)).first()
    if rating is None:
        rating = Rating(member_id=actor, destination_id=payload.destination_id, value=payload.value.value)
    rating.value = payload.value.value
    rating.reason = payload.comment.strip() or None
    session.add(response)
    session.add(rating)
    session.commit()
    return status(session, trip, actor)


def require_complete(session, trip):
    *_, current, responses, progress, stale, complete = context(session, trip)
    if not complete:
        raise HTTPException(409, "Every traveller must review all destination cards before group results are available.")
    return current, responses


@router.get("/trips/{trip_id}/review/results")
def results(trip_id: int, session: Session = Depends(get_session)):
    trip = _trip_or_404(session, trip_id)
    current, responses = require_complete(session, trip)
    strategy = RankingStrategy(trip.ranking_strategy)
    scored = score_destinations(session, trip, strategy)
    return {"recommendations": [_to_schema(r, strategy) for r in scored if r.destination.id in current.candidate_ids],
            "feedback": [{"member_id": r.member_id, "destination_id": r.destination_id,
                          "value": r.value, "comment": r.comment} for r in responses]}
