from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.enums import AssignmentStatus


class AssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    booking_id: UUID | None
    ride_occurrence_id: UUID | None
    driver_profile_id: UUID
    vehicle_id: UUID
    status: AssignmentStatus
    starts_at: datetime
    ends_at: datetime
    offer_expires_at: datetime | None
    responded_at: datetime | None
    rejection_reason: str | None
    cancellation_reason: str | None
    score: float | None
    ranking_breakdown: dict


class CandidateRead(BaseModel):
    driver_profile_id: UUID
    vehicle_id: UUID
    distance_meters: float
    score: float
    breakdown: dict


class OfferWrite(BaseModel):
    driver_profile_id: UUID
    vehicle_id: UUID


class RejectWrite(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class PassengerAssignmentRead(BaseModel):
    status: AssignmentStatus | None
    scheduled_at: datetime
