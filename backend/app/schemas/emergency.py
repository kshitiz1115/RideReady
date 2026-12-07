from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models.enums import EmergencyStatus


class EmergencyRideType(StrEnum):
    BOOKING = "booking"
    OCCURRENCE = "occurrence"


class EmergencyActivation(BaseModel):
    ride_type: EmergencyRideType
    ride_id: UUID
    incident_type: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9 _-]+$")
    description: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinates_together(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        return self


class EmergencyStatusChange(BaseModel):
    status: EmergencyStatus
    reason: str | None = Field(default=None, max_length=500)


class EmergencyStatusEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    previous_status: EmergencyStatus | None
    status: EmergencyStatus
    actor_user_id: UUID | None = None
    reason: str | None
    created_at: datetime


class EmergencyIncidentRead(BaseModel):
    id: UUID
    incident_reference: str
    status: EmergencyStatus
    incident_type: str
    description: str | None
    ride_type: EmergencyRideType | None
    ride_id: UUID | None
    driver_profile_id: UUID | None
    latitude: float | None
    longitude: float | None
    occurred_at: datetime
    created_at: datetime
    updated_at: datetime
    status_history: list[EmergencyStatusEventRead]


class EmergencyIncidentListRead(BaseModel):
    items: list[EmergencyIncidentRead]
    total: int
    limit: int
    offset: int
