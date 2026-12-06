from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import active_user, auth_rate_limit
from app.db.dependencies import get_db
from app.db.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.users import UserRead
from app.services.auth import (
    clear_auth_cookies,
    login,
    register,
    revoke_refresh,
    rotate_refresh,
    set_auth_cookies,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def user_response(user: User) -> UserRead:
    return UserRead(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        status=user.status,
        roles=[assignment.role for assignment in user.role_assignments],
        passenger_profile=user.passenger_profile,
    )


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(auth_rate_limit)])
def register_account(data: RegisterRequest, db: Session = Depends(get_db)) -> UserRead:
    return user_response(register(db, data))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(auth_rate_limit)])
def login_account(data: LoginRequest, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    _, access, refresh, expires_in, csrf = login(db, data)
    set_auth_cookies(response, refresh, csrf)
    return TokenResponse(access_token=access, expires_in=expires_in)


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(auth_rate_limit)])
def refresh_tokens(request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    _, access, refresh, expires_in, csrf = rotate_refresh(db, request)
    set_auth_cookies(response, refresh, csrf)
    return TokenResponse(access_token=access, expires_in=expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    revoke_refresh(db, request)
    clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserRead)
def auth_me(user: User = Depends(active_user)) -> UserRead:
    return user_response(user)
