from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.dependencies import active_user
from app.db.dependencies import get_db
from app.db.models import Notification, User
from app.schemas.notifications import (
    NotificationListRead,
    NotificationPreferencePatch,
    NotificationPreferenceRead,
    NotificationRead,
    UnreadCountRead,
)
from app.services.notifications import get_preferences

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListRead)
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    user: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    stmt = select(Notification).where(Notification.user_id == user.id)
    count_stmt = (
        select(func.count()).select_from(Notification).where(Notification.user_id == user.id)
    )
    if unread_only:
        stmt, count_stmt = (
            stmt.where(Notification.read_at.is_(None)),
            count_stmt.where(Notification.read_at.is_(None)),
        )
    items = list(
        db.scalars(
            stmt.order_by(Notification.created_at.desc(), Notification.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return NotificationListRead(
        items=items, total=db.scalar(count_stmt) or 0, limit=limit, offset=offset
    )


@router.get("/unread-count", response_model=UnreadCountRead)
def unread_count(user: User = Depends(active_user), db: Session = Depends(get_db)):
    count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    return UnreadCountRead(unread_count=count or 0)


@router.patch("/{notification_id}/read", response_model=NotificationRead)
def mark_read(
    notification_id: UUID, user: User = Depends(active_user), db: Session = Depends(get_db)
):
    item = db.scalar(
        select(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user.id)
        .with_for_update()
    )
    if item is None:
        from fastapi import HTTPException

        raise HTTPException(404, "Notification was not found.")
    item.read_at = item.read_at or datetime.now(UTC)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/read-all", response_model=UnreadCountRead)
def mark_all_read(user: User = Depends(active_user), db: Session = Depends(get_db)):
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    db.commit()
    return UnreadCountRead(unread_count=0)


@router.get("/preferences", response_model=NotificationPreferenceRead)
def preferences(user: User = Depends(active_user), db: Session = Depends(get_db)):
    return get_preferences(db, user.id)


@router.patch("/preferences", response_model=NotificationPreferenceRead)
def update_preferences(
    data: NotificationPreferencePatch,
    user: User = Depends(active_user),
    db: Session = Depends(get_db),
):
    item = get_preferences(db, user.id)
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item
