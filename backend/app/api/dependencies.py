from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from redis import Redis, RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.tokens import decode_access_token
from app.db.dependencies import get_db
from app.db.models import CaregiverRelationship, PassengerProfile, User
from app.db.models.enums import AccountStatus, CaregiverPermission, RelationshipStatus, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    user_id = decode_access_token(token)
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.role_assignments))
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired access token.")
    return user


def active_user(user: User = Depends(current_user)) -> User:
    if user.status is not AccountStatus.ACTIVE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is not active.")
    return user


def require_roles(*roles: UserRole) -> Callable:
    def check_roles(user: User = Depends(active_user)) -> User:
        actual = {assignment.role for assignment in user.role_assignments}
        if not actual.intersection(roles):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to access this resource.")
        return user

    return check_roles


def auth_rate_limit(request: Request) -> None:
    settings = get_settings()
    key = f"mobilitymate:auth:{request.url.path}:{request.client.host if request.client else 'unknown'}"
    client = Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1)
    try:
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, settings.auth_rate_window_seconds, nx=True)
        count, _ = pipe.execute()
    except RedisError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication is temporarily unavailable.") from exc
    finally:
        client.close()
    if count > settings.auth_rate_limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many authentication attempts. Try again later.")


def authorize_passenger_profile(
    passenger: PassengerProfile, user: User, db: Session, *, write: bool = False
) -> None:
    if passenger.user_id == user.id:
        return
    permitted = {CaregiverPermission.FULL}
    if not write:
        permitted.add(CaregiverPermission.VIEW_ONLY)
        permitted.add(CaregiverPermission.MANAGE_PROFILE)
        permitted.add(CaregiverPermission.MANAGE_BOOKINGS)
    else:
        permitted.add(CaregiverPermission.MANAGE_PROFILE)
    relationship = db.scalar(
        select(CaregiverRelationship).where(
            CaregiverRelationship.passenger_profile_id == passenger.id,
            CaregiverRelationship.caregiver_user_id == user.id,
            CaregiverRelationship.status == RelationshipStatus.ACTIVE,
            CaregiverRelationship.permission_level.in_(permitted),
        )
    )
    if relationship is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passenger profile was not found.")
