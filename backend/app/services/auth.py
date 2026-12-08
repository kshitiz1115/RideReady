from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.passwords import hash_password, verify_password
from app.core.tokens import make_access_token, opaque_token, token_hash
from app.db.models import PassengerProfile, RefreshTokenSession, User, UserRoleAssignment
from app.db.models.enums import AccountStatus, UserRole
from app.schemas.auth import LoginRequest, RegisterRequest

REFRESH_COOKIE = "mobilitymate_refresh"
CSRF_COOKIE = "mobilitymate_csrf"
CSRF_HEADER = "X-CSRF-Token"
_DUMMY_PASSWORD_HASH = hash_password("MobilityMate unavailable-account verifier")


def load_user(db: Session, user_id) -> User | None:
    return db.scalar(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.role_assignments), selectinload(User.passenger_profile))
    )


def _issue_refresh_session(db: Session, user_id, family_id=None) -> tuple[str, str, RefreshTokenSession]:
    settings = get_settings()
    refresh_value = opaque_token()
    csrf_value = opaque_token()
    session = RefreshTokenSession(
        user_id=user_id,
        family_id=family_id or uuid4(),
        token_hash=token_hash(refresh_value),
        csrf_token_hash=token_hash(csrf_value),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
    )
    db.add(session)
    db.flush()
    return refresh_value, csrf_value, session


def set_auth_cookies(response: Response, refresh_value: str, csrf_value: str) -> None:
    settings = get_settings()
    options = {
        "secure": settings.auth_cookie_secure,
        "samesite": settings.auth_cookie_samesite,
        "path": settings.auth_cookie_path,
        "domain": settings.auth_cookie_domain,
    }
    response.set_cookie(REFRESH_COOKIE, refresh_value, httponly=True, max_age=settings.refresh_token_days * 86400, **options)
    csrf_options = {**options, "path": "/"}
    response.set_cookie(CSRF_COOKIE, csrf_value, httponly=False, max_age=settings.refresh_token_days * 86400, **csrf_options)


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        REFRESH_COOKIE,
        path=settings.auth_cookie_path,
        domain=settings.auth_cookie_domain,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )
    response.delete_cookie(
        CSRF_COOKIE,
        path="/",
        domain=settings.auth_cookie_domain,
        secure=settings.auth_cookie_secure,
        httponly=False,
        samesite=settings.auth_cookie_samesite,
    )


def register(db: Session, data: RegisterRequest) -> User:
    user = User(
        full_name=data.full_name,
        email=str(data.email),
        phone_number=data.phone_number,
        password_hash=hash_password(data.password),
        status=AccountStatus.ACTIVE,
    )
    user.role_assignments.append(UserRoleAssignment(role=UserRole.PASSENGER))
    user.passenger_profile = PassengerProfile(user=user)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with that email or phone already exists.") from exc
    return load_user(db, user.id)


def login(db: Session, data: LoginRequest) -> tuple[User, str, str, int, str]:
    user = db.scalar(
        select(User)
        .where(User.email == str(data.email).lower())
        .options(selectinload(User.role_assignments), selectinload(User.passenger_profile))
    )
    if user is None or not verify_password(data.password, user.password_hash):
        if user is None:
            verify_password(data.password, _DUMMY_PASSWORD_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password.", headers={"WWW-Authenticate": "Bearer"})
    if user.status is not AccountStatus.ACTIVE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is not active.")
    if data.expected_role:
        from app.db.models.enums import UserRole
        try:
            expected = UserRole(data.expected_role)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The requested account role is invalid.") from exc
        if not any(assignment.role is expected for assignment in user.role_assignments):
            if expected is UserRole.DRIVER:
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    "This account does not have approved driver access. Open the driver application to begin verification.",
                )
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"This account is not registered for the {expected.value} experience.",
            )
    access, expires_in = make_access_token(user)
    refresh, csrf, _ = _issue_refresh_session(db, user.id)
    db.commit()
    return user, access, refresh, expires_in, csrf


def validate_csrf(request: Request, session: RefreshTokenSession) -> None:
    import hmac

    cookie_value = request.cookies.get(CSRF_COOKIE, "")
    header_value = request.headers.get(CSRF_HEADER, "")
    if (
        not cookie_value
        or not header_value
        or not hmac.compare_digest(cookie_value, header_value)
        or not hmac.compare_digest(token_hash(cookie_value), session.csrf_token_hash)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF validation failed.")


def rotate_refresh(db: Session, request: Request) -> tuple[User, str, str, int, str]:
    raw_token = request.cookies.get(REFRESH_COOKIE)
    if not raw_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh session is unavailable.")
    session = db.scalar(
        select(RefreshTokenSession)
        .where(RefreshTokenSession.token_hash == token_hash(raw_token))
        .with_for_update()
    )
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh session is unavailable.")
    validate_csrf(request, session)
    now = datetime.now(UTC)
    if session.revoked_at is not None:
        db.execute(
            update(RefreshTokenSession)
            .where(RefreshTokenSession.family_id == session.family_id, RefreshTokenSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh session is unavailable.")
    if session.expires_at <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh session is unavailable.")
    user = load_user(db, session.user_id)
    if user is None or user.status is not AccountStatus.ACTIVE:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh session is unavailable.")
    access, expires_in = make_access_token(user)
    new_refresh, csrf, successor = _issue_refresh_session(db, user.id, session.family_id)
    session.revoked_at = now
    session.replaced_by_session_id = successor.id
    db.commit()
    return user, access, new_refresh, expires_in, csrf


def revoke_refresh(db: Session, request: Request) -> None:
    raw_token = request.cookies.get(REFRESH_COOKIE)
    if not raw_token:
        return
    session = db.scalar(
        select(RefreshTokenSession).where(RefreshTokenSession.token_hash == token_hash(raw_token))
    )
    if session is None:
        return
    validate_csrf(request, session)
    if session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        db.commit()
