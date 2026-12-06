from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.enums import AssignmentStatus
from app.schemas.bookings import Coordinates


class AssignmentStatusEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    previous_status: AssignmentStatus | None
    status: AssignmentStatus
    actor_user_id: UUID | None
    reason: str | None
    created_at: datetime


class PublicAssignmentStatusEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    previous_status: AssignmentStatus | None
    status: AssignmentStatus
    created_at: datetime


class AssignmentRead(BaseModel):
    """Administrative representation. Contains internal matching diagnostics."""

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
    ranking_breakdown: dict[str, Any]
    created_by_user_id: UUID | None
    accepted_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime
    status_history: list[AssignmentStatusEventRead] = Field(default_factory=list)


class PublicDriverRead(BaseModel):
    driver_profile_id: UUID
    display_name: str
    years_experience: int | None


class PublicVehicleRead(BaseModel):
    vehicle_id: UUID
    make: str
    model: str
    model_year: int | None
    colour: str | None
    registration_number: str
    registration_region: str
    seating_capacity: int
    wheelchair_accessible: bool
    wheelchair_spaces: int
    capabilities: list[str]


class OperationalAccessibilityRequirement(BaseModel):
    """Structured operational requirements only; excludes passenger notes/instructions."""

    need: str | None = None
    requires_wheelchair_access: bool = False
    requires_ramp: bool = False
    requires_lift: bool = False
    requires_wheelchair_securement: bool = False
    requires_step_free_entry: bool = False
    requires_assisted_entry: bool = False
    requires_transfer_assistance: bool = False
    requires_extra_luggage_space: bool = False
    requires_oxygen_storage: bool = False
    required_capabilities: list[str] = Field(default_factory=list)


class DriverAssignmentRead(BaseModel):
    """Driver-authorized view with operational ride details and no matching diagnostics."""

    id: UUID
    booking_id: UUID | None
    ride_occurrence_id: UUID | None
    driver_profile_id: UUID
    vehicle_id: UUID
    status: AssignmentStatus
    scheduled_at: datetime
    ends_at: datetime
    timezone_name: str
    pickup_label: str
    pickup: Coordinates
    dropoff_label: str
    dropoff: Coordinates
    passenger_count: int
    accessibility_requirements: list[OperationalAccessibilityRequirement]
    vehicle: PublicVehicleRead
    offer_expires_at: datetime | None
    responded_at: datetime | None
    rejection_reason: str | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime
    status_history: list[PublicAssignmentStatusEventRead] = Field(default_factory=list)


class PassengerAssignmentDetailRead(BaseModel):
    """Passenger-authorized view. Never includes ranking or internal review data."""

    id: UUID
    booking_id: UUID | None
    ride_occurrence_id: UUID | None
    status: AssignmentStatus
    scheduled_at: datetime
    ends_at: datetime
    timezone_name: str
    pickup_label: str
    pickup: Coordinates
    dropoff_label: str
    dropoff: Coordinates
    passenger_count: int
    driver: PublicDriverRead | None
    vehicle: PublicVehicleRead | None
    offer_expires_at: datetime | None
    created_at: datetime
    updated_at: datetime
    status_history: list[PublicAssignmentStatusEventRead] = Field(default_factory=list)


class PassengerAssignmentRead(BaseModel):
    """Backward-compatible current tracking response plus authorized assignment history."""

    status: AssignmentStatus | None
    scheduled_at: datetime
    booking_id: UUID | None = None
    ride_occurrence_id: UUID | None = None
    timezone_name: str = "UTC"
    ride_status: str | None = None
    tracking_status: Literal["unassigned", "offered", "assigned", "cancelled", "no_match"] = "unassigned"
    message: str = "No driver has been assigned yet."
    current_assignment: PassengerAssignmentDetailRead | None = None
    history: list[PassengerAssignmentDetailRead] = Field(default_factory=list)


class CandidateRead(BaseModel):
    driver_profile_id: UUID
    vehicle_id: UUID
    distance_meters: float
    score: float
    breakdown: dict[str, Any]


class CandidateEvaluationRead(BaseModel):
    driver_profile_id: UUID
    driver_display_name: str
    vehicle_id: UUID | None
    eligible: bool
    exclusion_reasons: list[str] = Field(default_factory=list)
    distance_meters: float | None = None
    score: float | None = None
    breakdown: dict[str, Any] = Field(default_factory=dict)


class MatchingQueueItemRead(BaseModel):
    target_type: Literal["booking", "occurrence"]
    target_id: UUID
    booking_id: UUID | None = None
    ride_occurrence_id: UUID | None = None
    ride_status: str
    scheduled_at: datetime
    timezone_name: str
    pickup_label: str
    dropoff_label: str
    passenger_count: int
    assignment_status: AssignmentStatus | None = None
    eligible_candidate_count: int
    matching_outcome: Literal["eligible_candidates_available", "no_eligible_candidates"]


class OfferWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    driver_profile_id: UUID
    vehicle_id: UUID


class ManualAssignmentWrite(OfferWrite):
    reason: str = Field(min_length=3, max_length=500)


class ReassignmentWrite(OfferWrite):
    reason: str = Field(min_length=3, max_length=500)


class RejectWrite(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
