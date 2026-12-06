from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException, Request
from sqlalchemy import select

from app.api.dependencies import auth_rate_limit, require_roles
from app.core.config import get_settings
from app.core.passwords import hash_password, verify_password
from app.core.tokens import token_hash
from app.db.models import (
    DriverProfile,
    PassengerProfile,
    RefreshTokenSession,
    User,
    UserRoleAssignment,
)
from app.db.models.enums import AccountStatus, UserRole

PASSWORD = "MobilitySecure!2026"


def registration(email="passenger@example.com", phone="+14155550111", **overrides):
    return {
        "full_name": "Avery Passenger",
        "email": email,
        "phone_number": phone,
        "password": PASSWORD,
        **overrides,
    }


def register(client, email="passenger@example.com", phone="+14155550111", **overrides):
    return client.post("/api/v1/auth/register", json=registration(email, phone, **overrides))


def login(client, email="passenger@example.com"):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_successful_passenger_registration_creates_argon_hash_and_profile(client, db_session):
    response = register(client)
    assert response.status_code == 201
    assert response.json()["roles"] == ["passenger"]
    assert response.json()["passenger_profile"] is not None
    user = db_session.scalar(select(User).where(User.email == "passenger@example.com"))
    assert user is not None and user.password_hash.startswith("$argon2id$")
    assert verify_password(PASSWORD, user.password_hash)
    assert user.passenger_profile is not None


def test_duplicate_email_and_phone_are_conflicts(client):
    assert register(client).status_code == 201
    assert register(client, phone="+14155550112").status_code == 409
    assert register(client, email="other@example.com").status_code == 409


@pytest.mark.parametrize("payload", [
    {"email": "not-an-email"},
    {"password": "short"},
    {"phone_number": "555"},
])
def test_invalid_email_phone_and_weak_password_are_rejected(client, payload):
    response = register(client, **payload)
    assert response.status_code == 422
    if "phone_number" in payload:
        assert response.json()["error"]["fields"]["phone_number"].startswith("Enter a valid phone number")
    if "password" in payload:
        assert payload["password"] not in response.text


def test_public_registration_cannot_assign_privileged_roles(client):
    response = register(client, roles=["admin", "driver"])
    assert response.status_code == 422
    created = register(client, email="new@example.com", phone="+14155550113")
    assert created.status_code == 201
    assert created.json()["roles"] == ["passenger"]


def test_login_issues_short_access_token_and_httponly_refresh_cookie(client, db_session):
    register(client)
    response = client.post("/api/v1/auth/login", json={"email": "passenger@example.com", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["expires_in"] == get_settings().access_token_minutes * 60
    claims = jwt.decode(response.json()["access_token"], get_settings().jwt_secret_key,
                        algorithms=["HS256"], audience=get_settings().jwt_audience,
                        issuer=get_settings().jwt_issuer)
    assert claims["roles"] == ["passenger"]
    assert "password_hash" not in response.json()
    cookie = response.cookies.get("mobilitymate_refresh")
    assert cookie
    set_cookies = response.headers.get_list("set-cookie")
    refresh_cookie_header = next(header.lower() for header in set_cookies if header.startswith("mobilitymate_refresh="))
    csrf_cookie_header = next(header.lower() for header in set_cookies if header.startswith("mobilitymate_csrf="))
    assert "httponly" in refresh_cookie_header and "path=/api/v1/auth" in refresh_cookie_header
    assert "httponly" not in csrf_cookie_header and "path=/;" in csrf_cookie_header
    user = db_session.scalar(select(User).where(User.email == "passenger@example.com"))
    stored_session = db_session.scalar(select(RefreshTokenSession).where(
        RefreshTokenSession.user_id == user.id, RefreshTokenSession.token_hash == token_hash(cookie),
    ))
    assert stored_session is not None and stored_session.token_hash == token_hash(cookie)
    assert cookie != stored_session.token_hash
    session = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"})
    assert session.status_code == 200


def test_incorrect_password_expired_token_and_invalid_signature_are_rejected(client):
    register(client)
    bad_login = client.post("/api/v1/auth/login", json={"email": "passenger@example.com", "password": "Wrong!Password2026"})
    assert bad_login.status_code == 401
    settings = get_settings()
    base = {"sub": "00000000-0000-0000-0000-000000000001", "iat": datetime.now(UTC),
            "iss": settings.jwt_issuer, "aud": settings.jwt_audience, "type": "access", "roles": ["passenger"]}
    expired = jwt.encode({**base, "exp": datetime.now(UTC) - timedelta(minutes=1)}, settings.jwt_secret_key, algorithm="HS256")
    forged = jwt.encode({**base, "exp": datetime.now(UTC) + timedelta(minutes=2)}, "x" * 40, algorithm="HS256")
    for token in (expired, forged):
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


def test_refresh_rotation_reuse_detection_revokes_family(client, db_session):
    register(client)
    client.post("/api/v1/auth/login", json={"email": "passenger@example.com", "password": PASSWORD})
    old_refresh = client.cookies.get("mobilitymate_refresh")
    old_csrf = client.cookies.get("mobilitymate_csrf")
    refreshed = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": old_csrf})
    assert refreshed.status_code == 200
    current_refresh = client.cookies.get("mobilitymate_refresh")
    current_csrf = client.cookies.get("mobilitymate_csrf")
    assert current_refresh != old_refresh
    user = db_session.scalar(select(User).where(User.email == "passenger@example.com"))
    original_session = db_session.scalar(select(RefreshTokenSession).where(
        RefreshTokenSession.user_id == user.id, RefreshTokenSession.token_hash == token_hash(old_refresh),
    ))
    family_id = original_session.family_id
    assert db_session.query(RefreshTokenSession).filter_by(family_id=family_id).count() == 2
    reused = client.post("/api/v1/auth/refresh", headers={
        "Cookie": f"mobilitymate_refresh={old_refresh}; mobilitymate_csrf={old_csrf}",
        "X-CSRF-Token": old_csrf,
    })
    assert reused.status_code == 401
    latest = client.post("/api/v1/auth/refresh", headers={
        "Cookie": f"mobilitymate_refresh={current_refresh}; mobilitymate_csrf={current_csrf}",
        "X-CSRF-Token": current_csrf,
    })
    assert latest.status_code == 401
    rows = db_session.scalars(select(RefreshTokenSession).where(RefreshTokenSession.family_id == family_id)).all()
    assert all(row.revoked_at is not None for row in rows)


def test_refresh_requires_csrf_and_logout_revokes_session(client, db_session):
    register(client)
    token = login(client)
    denied = client.post("/api/v1/auth/refresh")
    assert denied.status_code == 403
    csrf = client.cookies.get("mobilitymate_csrf")
    refresh = client.cookies.get("mobilitymate_refresh")
    logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 204
    assert "mobilitymate_refresh" not in client.cookies
    user = db_session.scalar(select(User).where(User.email == "passenger@example.com"))
    stored_session = db_session.scalar(select(RefreshTokenSession).where(
        RefreshTokenSession.user_id == user.id, RefreshTokenSession.token_hash == token_hash(refresh),
    ))
    assert stored_session.revoked_at is not None
    assert client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_unauthenticated_profile_access_is_rejected(client):
    assert client.get("/api/v1/users/me").status_code == 401


def test_passenger_role_authorization_and_non_escalating_profile_updates(client, db_session):
    registered = register(client)
    token = login(client)
    user = db_session.scalar(select(User).where(User.email == "passenger@example.com"))
    assert user is not None
    passenger_gate = require_roles(UserRole.PASSENGER)
    assert passenger_gate(user=user) is user
    with pytest.raises(HTTPException) as error:
        require_roles(UserRole.ADMIN)(user=user)
    assert error.value.status_code == 403
    denied = client.patch("/api/v1/users/me", json={"full_name": "Changed", "roles": ["admin"]},
                          headers={"Authorization": f"Bearer {token}"})
    assert denied.status_code == 422
    assert "admin" not in [role.value for role in (assignment.role for assignment in user.role_assignments)]
    update = client.patch("/api/v1/users/me", json={"full_name": "Avery Updated"},
                          headers={"Authorization": f"Bearer {token}"})
    assert update.status_code == 200
    assert update.json()["full_name"] == "Avery Updated"
    assert registered.json()["id"] == update.json()["id"]


def test_driver_and_admin_role_authorization(client, db_session):
    for email, role in (("driver@example.com", UserRole.DRIVER), ("admin@example.com", UserRole.ADMIN)):
        user = User(email=email, full_name=role.value.title(), password_hash="$argon2id$test-only", status=AccountStatus.ACTIVE)
        user.role_assignments.append(UserRoleAssignment(role=role))
        db_session.add(user)
        db_session.flush()
        assert require_roles(role)(user=user) is user
        with pytest.raises(HTTPException):
            require_roles(UserRole.PASSENGER)(user=user)


def test_caregiver_access_requires_acceptance_and_permission(client, db_session):
    passenger = register(client)
    passenger_token = login(client)
    register(client, email="caregiver@example.com", phone="+14155550112")
    invite = client.post("/api/v1/caregiver-relationships", json={
        "caregiver_email": "caregiver@example.com", "permission_level": "view_only"
    }, headers={"Authorization": f"Bearer {passenger_token}"})
    assert invite.status_code == 201
    relation_id = invite.json()["id"]
    caregiver_token = login(client, "caregiver@example.com")
    passenger_id = passenger.json()["id"]
    profile = client.get(f"/api/v1/users/{passenger_id}/passenger-profile",
                         headers={"Authorization": f"Bearer {caregiver_token}"})
    assert profile.status_code == 404
    accept = client.post(f"/api/v1/caregiver-relationships/{relation_id}/decision", json={"approve": True},
                         headers={"Authorization": f"Bearer {caregiver_token}"})
    assert accept.status_code == 200 and accept.json()["status"] == "active"
    caregiver_user = db_session.scalar(select(User).where(User.email == "caregiver@example.com"))
    assert caregiver_user is not None
    assert UserRole.CAREGIVER in {role.role for role in caregiver_user.role_assignments}
    profile = client.get(f"/api/v1/users/{passenger_id}/passenger-profile",
                         headers={"Authorization": f"Bearer {caregiver_token}"})
    assert profile.status_code == 200
    update = client.patch(f"/api/v1/users/{passenger_id}/passenger-profile",
                          json={"assistance_instructions": "Unauthorized"},
                          headers={"Authorization": f"Bearer {caregiver_token}"})
    assert update.status_code == 404
    assert db_session.get(PassengerProfile, passenger.json()["passenger_profile"]["id"]) is not None


def test_user_cannot_modify_another_users_profile(client):
    target = register(client)
    token = login(client)
    register(client, email="stranger@example.com", phone="+14155550114")
    stranger_token = login(client, "stranger@example.com")
    response = client.patch(f"/api/v1/users/{target.json()['id']}/passenger-profile",
                            json={"assistance_instructions": "No"},
                            headers={"Authorization": f"Bearer {stranger_token}"})
    assert response.status_code == 404
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_passenger_accessibility_profile_can_be_read_and_updated(client):
    register(client)
    token = login(client)
    headers = {"Authorization": f"Bearer {token}"}
    profile = client.get("/api/v1/users/me/passenger-profile", headers=headers)
    assert profile.status_code == 200
    updated = client.patch("/api/v1/users/me/passenger-profile", json={
        "assistance_preference": "some_assistance",
        "accessibility_requirements": [{
            "need": "wheelchair", "mobility_device": "manual_wheelchair",
            "requires_wheelchair_access": True, "requires_ramp": True,
        }],
    }, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["assistance_preference"] == "some_assistance"
    assert updated.json()["accessibility_requirements"][0]["need"] == "wheelchair"
    invalid = client.patch("/api/v1/users/me/passenger-profile", json={
        "accessibility_requirements": [
            {"need": "wheelchair", "mobility_device": "manual_wheelchair"},
            {"need": "wheelchair", "mobility_device": "powered_wheelchair"},
        ],
    }, headers=headers)
    assert invalid.status_code == 422


def test_auth_rate_limit_uses_redis_and_returns_429():
    from redis import Redis

    from app.core.config import get_settings

    key = "mobilitymate:auth:/api/v1/auth/login:127.0.0.9"
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    redis.delete(key)
    request = Request({
        "type": "http", "method": "POST", "scheme": "http", "path": "/api/v1/auth/login",
        "query_string": b"", "headers": [], "client": ("127.0.0.9", 5000), "server": ("test", 80),
    })
    try:
        for _ in range(get_settings().auth_rate_limit):
            auth_rate_limit(request)
        with pytest.raises(HTTPException) as error:
            auth_rate_limit(request)
        assert error.value.status_code == 429
    finally:
        redis.delete(key)
        redis.close()


def test_driver_role_requires_admin_onboarding_and_approval(client, db_session):
    candidate_response = register(client)
    candidate_token = login(client)
    admin = User(
        email="operations@example.com", full_name="Operations Admin", password_hash=hash_password(PASSWORD),
        status=AccountStatus.ACTIVE,
    )
    admin.role_assignments.append(UserRoleAssignment(role=UserRole.ADMIN))
    db_session.add(admin)
    db_session.flush()

    onboarding = {
        "user_id": candidate_response.json()["id"], "licence_number": "TEST-LICENCE-22",
        "licence_issuing_country": "us", "licence_expiry": "2028-12-31",
    }
    denied = client.post("/api/v1/admin/drivers/onboarding", json=onboarding,
                         headers={"Authorization": f"Bearer {candidate_token}"})
    assert denied.status_code == 403
    admin_token = login(client, "operations@example.com")
    created = client.post("/api/v1/admin/drivers/onboarding", json=onboarding,
                          headers={"Authorization": f"Bearer {admin_token}"})
    assert created.status_code == 201
    assert created.json()["verification_status"] == "pending"
    assert created.json()["background_status"] == "pending"
    assert "licence_number" not in created.json()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {candidate_token}"}).json()["roles"] == ["passenger"]

    profile_id = created.json()["id"]
    completed_application = client.patch("/api/v1/drivers/me/application", headers={
        "Authorization": f"Bearer {candidate_token}",
    }, json={
        "legal_name": "Avery Passenger", "address": "20 Main Street, Sample City", "date_of_birth": "1988-07-12",
        "licence_number": "TEST-LICENCE-22", "licence_issuing_country": "US", "licence_expiry": "2028-12-31",
        "years_experience": 12, "emergency_contact_name": "Sam Passenger", "emergency_contact_phone": "+14155550124",
    })
    assert completed_application.status_code == 200, completed_application.text
    assert completed_application.json()["legal_name"] == "Avery Passenger"
    incomplete = client.post(f"/api/v1/admin/drivers/{profile_id}/decision", json={
        "verification_status": "verified", "background_status": "pending",
    }, headers={"Authorization": f"Bearer {admin_token}"})
    assert incomplete.status_code == 422
    approved = client.post(f"/api/v1/admin/drivers/{profile_id}/decision", json={
        "verification_status": "verified", "background_status": "cleared",
    }, headers={"Authorization": f"Bearer {admin_token}"})
    assert approved.status_code == 200
    assert approved.json()["verification_status"] == "verified"
    current_token = login(client)
    current_user = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {current_token}"})
    assert set(current_user.json()["roles"]) == {"passenger", "driver"}
    driver_profile = db_session.scalar(select(DriverProfile).where(DriverProfile.user_id == candidate_response.json()["id"]))
    assert driver_profile is not None and driver_profile.verified_at is not None
