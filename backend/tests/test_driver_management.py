from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.core.passwords import hash_password
from app.db.models import DriverProfile, User, UserRoleAssignment
from app.db.models.enums import AccountStatus, UserRole, VerificationStatus


def create_account(client, email: str, phone: str) -> tuple[str, str]:
    created = client.post("/api/v1/auth/register", json={
        "full_name": "Driver Candidate",
        "email": email,
        "phone_number": phone,
        "password": "MobilitySecure!2026",
    })
    assert created.status_code == 201, created.text
    result = client.post("/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"})
    assert result.status_code == 200, result.text
    return created.json()["id"], result.json()["access_token"]


def make_admin(db_session) -> tuple[User, str]:
    email = f"admin-{uuid4()}@example.com"
    admin = User(email=email, phone_number=None, full_name="Operations Admin", password_hash=hash_password("MobilitySecure!2026"))
    admin.status = AccountStatus.ACTIVE
    admin.role_assignments.append(UserRoleAssignment(role=UserRole.ADMIN))
    db_session.add(admin)
    db_session.flush()
    return admin, email


def application_body():
    return {
        "legal_name": "Driver Candidate",
        "address": "20 Main Street, Sample City",
        "date_of_birth": "1988-07-12",
        "licence_number": f"LIC-{uuid4().hex[:12]}",
        "licence_issuing_country": "US",
        "licence_expiry": (date.today() + timedelta(days=500)).isoformat(),
        "years_experience": 12,
        "emergency_contact_name": "Sam Candidate",
        "emergency_contact_phone": "+14155550124",
    }


def test_self_onboarding_does_not_grant_driver_role_until_admin_approval(client, db_session):
    user_id, token = create_account(client, f"driver-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    headers = {"Authorization": f"Bearer {token}"}
    submitted = client.post("/api/v1/drivers/me/application", json=application_body(), headers=headers)
    assert submitted.status_code == 201, submitted.text
    profile_id = submitted.json()["id"]
    assert submitted.json()["verification_status"] == "pending"
    assert client.post("/api/v1/drivers/me/application", json=application_body(), headers=headers).status_code == 409
    assert client.post("/api/v1/drivers/me/vehicles", json={}, headers=headers).status_code == 403

    roles_before = client.get("/api/v1/auth/me", headers=headers).json()["roles"]
    assert "driver" not in roles_before

    _, email = make_admin(db_session)
    admin_login = client.post("/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"})
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    listing = client.get("/api/v1/admin/drivers", headers=admin_headers)
    assert listing.status_code == 200, listing.text
    assert any(item["profile"]["id"] == profile_id for item in listing.json())
    approved = client.post(f"/api/v1/admin/drivers/{profile_id}/review", headers=admin_headers, json={
        "verification_status": "verified", "background_status": "cleared", "reason": "Approved after review",
    })
    assert approved.status_code == 200, approved.text
    assert "driver" in client.get("/api/v1/auth/me", headers=headers).json()["roles"]
    assert db_session.scalar(select(DriverProfile).where(DriverProfile.user_id == user_id)).verification_status is VerificationStatus.VERIFIED
    assert client.get("/api/v1/admin/drivers", headers=headers).status_code == 403


def test_vehicle_registration_capabilities_and_admin_review(client, db_session):
    _, token = create_account(client, f"driver-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    headers = {"Authorization": f"Bearer {token}"}
    app = client.post("/api/v1/drivers/me/application", json=application_body(), headers=headers)
    profile_id = app.json()["id"]
    _, admin_email = make_admin(db_session)
    admin_token = client.post("/api/v1/auth/login", json={"email": admin_email, "password": "MobilitySecure!2026"}).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    client.post(f"/api/v1/admin/drivers/{profile_id}/review", headers=admin_headers, json={
        "verification_status": "verified", "background_status": "cleared",
    })

    vehicle_data = {
        "registration_number": f"MM{uuid4().hex[:8].upper()}", "registration_region": "KA01", "make": "Example Motors",
        "model": "Access", "model_year": 2022, "colour": "Blue", "category": "van",
        "seating_capacity": 5, "wheelchair_accessible": True, "wheelchair_spaces": 1,
        "capabilities": ["wheelchair_ramp", "step_free_entry", "extra_luggage_space"],
    }
    vehicle = client.post("/api/v1/drivers/me/vehicles", headers=headers, json=vehicle_data)
    assert vehicle.status_code == 201, vehicle.text
    assert set(vehicle.json()["capabilities"]) == {"wheelchair_ramp", "step_free_entry", "extra_luggage_space"}
    assert vehicle.json()["verification_status"] == "pending"
    assert client.post("/api/v1/drivers/me/vehicles", headers=headers, json=vehicle_data).status_code == 409

    denied = client.post(f"/api/v1/admin/vehicles/{vehicle.json()['id']}/review", headers=headers, json={"verification_status": "verified"})
    assert denied.status_code == 403
    approved = client.post(f"/api/v1/admin/vehicles/{vehicle.json()['id']}/review", headers=admin_headers, json={"verification_status": "verified"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["verification_status"] == "verified"


def test_private_document_upload_review_and_access_control(client, db_session, tmp_path, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "driver_document_storage_path", tmp_path)
    _, token = create_account(client, f"driver-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    headers = {"Authorization": f"Bearer {token}"}
    application = client.post("/api/v1/drivers/me/application", json=application_body(), headers=headers)
    profile_id = application.json()["id"]

    invalid = client.post("/api/v1/drivers/me/documents?document_type=driving_licence", headers={**headers, "Content-Type": "application/pdf"}, content=b"not a pdf")
    assert invalid.status_code == 415
    uploaded = client.post("/api/v1/drivers/me/documents?document_type=driving_licence", headers={**headers, "Content-Type": "application/pdf"}, content=b"%PDF-1.7\nprivate test evidence")
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    assert uploaded.json()["file_size"] > 0
    assert "storage_key" not in uploaded.json()
    owner_download = client.get(f"/api/v1/drivers/me/documents/{document_id}", headers=headers)
    assert owner_download.status_code == 200 and owner_download.content.startswith(b"%PDF-")

    _, stranger_token = create_account(client, f"passenger-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    stranger_download = client.get(f"/api/v1/drivers/me/documents/{document_id}", headers={"Authorization": f"Bearer {stranger_token}"})
    assert stranger_download.status_code == 404

    _, admin_email = make_admin(db_session)
    admin_token = client.post("/api/v1/auth/login", json={"email": admin_email, "password": "MobilitySecure!2026"}).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    assert client.get(f"/api/v1/admin/documents/{document_id}/content", headers=headers).status_code == 403
    review = client.post(f"/api/v1/admin/documents/{document_id}/review", headers=admin_headers, json={"status": "verified", "reason": "Legible"})
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "verified"
    download = client.get(f"/api/v1/admin/documents/{document_id}/content", headers=admin_headers)
    assert download.status_code == 200 and download.content.startswith(b"%PDF-")
    assert db_session.get(DriverProfile, profile_id) is not None


def test_driver_availability_and_schedule_are_owner_and_approval_gated(client, db_session):
    _, token = create_account(client, f"driver-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    headers = {"Authorization": f"Bearer {token}"}
    application = client.post("/api/v1/drivers/me/application", json=application_body(), headers=headers)
    profile_id = application.json()["id"]
    assert client.patch("/api/v1/drivers/me/availability", headers=headers, json={"is_available": True}).status_code == 403
    _, admin_email = make_admin(db_session)
    admin_headers = {"Authorization": "Bearer " + client.post("/api/v1/auth/login", json={"email": admin_email, "password": "MobilitySecure!2026"}).json()["access_token"]}
    assert client.post(f"/api/v1/admin/drivers/{profile_id}/review", headers=admin_headers, json={"verification_status": "verified", "background_status": "cleared"}).status_code == 200
    updated = client.patch("/api/v1/drivers/me/availability", headers=headers, json={"is_available": True})
    assert updated.status_code == 200 and updated.json()["is_available"] is True
    schedule = client.put("/api/v1/drivers/me/availability/schedule", headers=headers, json=[{"weekday": 1, "start_time": "08:30:00", "end_time": "16:30:00"}])
    assert schedule.status_code == 200, schedule.text
    assert schedule.json()[0]["weekday"] == 1


def test_application_resource_is_private_and_rejection_can_be_corrected(client, db_session):
    _, token = create_account(client, f"driver-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/v1/drivers/me/application", json=application_body()).status_code == 401
    application = client.post("/api/v1/drivers/me/application", json=application_body(), headers=headers)
    profile_id = application.json()["id"]
    _, stranger_token = create_account(client, f"stranger-{uuid4()}@example.com", f"+1415555{uuid4().int % 10_000:04d}")
    assert client.get("/api/v1/drivers/me", headers={"Authorization": f"Bearer {stranger_token}"}).status_code == 404

    _, admin_email = make_admin(db_session)
    admin_headers = {"Authorization": "Bearer " + client.post("/api/v1/auth/login", json={
        "email": admin_email, "password": "MobilitySecure!2026",
    }).json()["access_token"]}
    denied = client.post(f"/api/v1/admin/drivers/{profile_id}/review", headers=headers, json={"verification_status": "rejected", "reason": "Missing item"})
    assert denied.status_code == 403
    rejected = client.post(f"/api/v1/admin/drivers/{profile_id}/review", headers=admin_headers, json={
        "verification_status": "rejected", "background_status": "review_required", "reason": "Please correct the licence details.",
    })
    assert rejected.status_code == 200 and rejected.json()["review_feedback"] == "Please correct the licence details."
    assert "driver" not in client.get("/api/v1/auth/me", headers=headers).json()["roles"]
    corrected = application_body()
    corrected["licence_number"] = f"UPDATED-{uuid4().hex[:10]}"
    resubmitted = client.patch("/api/v1/drivers/me/application", headers=headers, json=corrected)
    assert resubmitted.status_code == 200, resubmitted.text
    assert resubmitted.json()["verification_status"] == "pending"
