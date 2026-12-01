from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlmodel import Session, select

from app.db import get_session
from app.models import Trip, Approval
from app.schemas import TripCreate, TripRead, TripUpdate

router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("", response_model=TripRead, status_code=201)
def create_trip(payload: TripCreate, session: Session = Depends(get_session)) -> Trip:
    trip = Trip(**payload.model_dump())
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return trip


@router.get("", response_model=list[TripRead])
def list_trips(session: Session = Depends(get_session)) -> list[Trip]:
    return list(session.exec(select(Trip)).all())


@router.get("/{trip_id}", response_model=TripRead)
def get_trip(trip_id: int, session: Session = Depends(get_session)) -> Trip:
    trip = session.get(Trip, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="trip not found")
    return trip


@router.patch("/{trip_id}", response_model=TripRead)
def update_trip(
    trip_id: int, payload: TripUpdate, session: Session = Depends(get_session)
) -> Trip:
    trip = session.get(Trip, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="trip not found")
    if payload.selected_destination_id is not None:
        from app.routers.review import context, require_complete
        current = context(session, trip)[4]
        if current:
            require_complete(session, trip)
            if payload.selected_destination_id not in current.candidate_ids:
                raise HTTPException(400, "Choose a destination from the reviewed shortlist.")
    if payload.days is not None and payload.days < 1:
        raise HTTPException(422, "Trip length must be at least one day.")
    if payload.selected_destination_id is not None and payload.selected_destination_id != trip.selected_destination_id:
        for approval in session.exec(select(Approval).where(Approval.trip_id == trip_id)).all():
            session.delete(approval)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(trip, key, value)
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return trip


@router.delete("/{trip_id}", status_code=204)
def delete_trip(trip_id: int, session: Session = Depends(get_session)) -> Response:
    trip = session.get(Trip, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="trip not found")
    session.delete(trip)
    session.commit()
    return Response(status_code=204)
