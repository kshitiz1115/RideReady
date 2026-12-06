import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from fastapi import HTTPException, status

from app.core.config import get_settings
from app.db.models import User

ALGORITHM = "HS256"


def _secret() -> str:
    secret = get_settings().jwt_secret_key
    if len(secret.encode()) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes.")
    return secret


def make_access_token(user: User) -> tuple[str, int]:
    settings = get_settings()
    expires_in = settings.access_token_minutes * 60
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),
        "roles": sorted(role.role.value for role in user.role_assignments),
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "jti": secrets.token_urlsafe(16),
        "type": "access",
    }
    return jwt.encode(claims, _secret(), algorithm=ALGORITHM), expires_in


def decode_access_token(token: str) -> UUID:
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            _secret(),
            algorithms=[ALGORITHM],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "exp", "iat", "iss", "aud", "type"]},
        )
        if claims.get("type") != "access":
            raise jwt.InvalidTokenError("Wrong token type")
        return UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token.", headers={"WWW-Authenticate": "Bearer"}) from exc


def opaque_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
