from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    category: str
    event_type: str
    title: str
    message: str
    related_entity_type: str | None
    related_entity_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationListRead(BaseModel):
    items: list[NotificationRead]
    total: int
    limit: int
    offset: int


class UnreadCountRead(BaseModel):
    unread_count: int


class NotificationPreferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    in_app_enabled: bool
    email_enabled: bool
    booking_updates: bool
    assignment_updates: bool
    billing_updates: bool
    reminders: bool
    updated_at: datetime


class NotificationPreferencePatch(BaseModel):
    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    booking_updates: bool | None = None
    assignment_updates: bool | None = None
    billing_updates: bool | None = None
    reminders: bool | None = None


class NotificationFilter(BaseModel):
    unread_only: bool = False
