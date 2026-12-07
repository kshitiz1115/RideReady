from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import func, select

from app.core.passwords import hash_password
from app.db.models import (
    Booking,
    DriverProfile,
    EmergencyIncident,
    EmergencyIncidentStatusEvent,
    Notification,
    NotificationOutbox,
    PassengerProfile,
    RideAssignment,
    TrustedContact,
    User,
    UserRoleAssignment,
    Vehicle,
)
from app.db.models.enums import (
    AccountStatus,
    AssignmentStatus,
    BackgroundCheckStatus,
    BookingStatus,
    UserRole,
    VerificationStatus,
)
from app.schemas.emergency import EmergencyActivation
from app.services import emergency as emergency_service
from app.services.notifications import process_outbox_row


def passenger(client, name="SOS Passenger"):
    email = f"sos-{uuid4()}@example.com"
    result = client.post("/api/v1/auth/register", json={
        "full_name": name,
        "email": email,
        "phone_number": f"+1415555{uuid4().int % 10000:04d}",
        "password": "MobilitySecure!2026",
    })
    assert result.status_code == 201, result.text
    token = client.post("/api/v1/auth/login", json={
        "email": email, "password": "MobilitySecure!2026",
    }).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, result.json()["id"]


def active_ride(client, db_session, passenger_headers, passenger_user_id):
    now = datetime.now(UTC)
    passenger_profile = db_session.scalar(select(PassengerProfile).where(
        PassengerProfile.user_id == passenger_user_id
    ))
    driver_user = User(
        email=f"sos-driver-{uuid4()}@example.com", full_name="Assigned Driver",
        phone_number=f"+1415555{uuid4().int % 10000:04d}",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
    )
    driver_user.role_assignments.append(UserRoleAssignment(role=UserRole.DRIVER))
    db_session.add(driver_user)
    db_session.flush()
    driver = DriverProfile(
        user_id=driver_user.id, licence_number=f"LIC-{uuid4().hex[:12]}",
        licence_issuing_country="US", licence_expiry=(now + timedelta(days=365)).date(),
        verification_status=VerificationStatus.VERIFIED,
        background_status=BackgroundCheckStatus.CLEARED,
    )
    db_session.add(driver)
    db_session.flush()
    vehicle = Vehicle(
        driver_profile_id=driver.id, registration_number=f"SOS{uuid4().hex[:8].upper()}",
        registration_region="CA", make="Accessible", model="Van", seating_capacity=4,
        verification_status=VerificationStatus.VERIFIED,
    )
    db_session.add(vehicle)
    booking = Booking(
        passenger_profile_id=passenger_profile.id,
        driver_profile_id=driver.id,
        vehicle=vehicle,
        status=BookingStatus.CONFIRMED,
        scheduled_at=now,
        pickup_label="Pickup",
        pickup_location=WKTElement("POINT(-122.4 37.7)", srid=4326),
        dropoff_label="Clinic",
        dropoff_location=WKTElement("POINT(-122.3 37.8)", srid=4326),
    )
    db_session.add(booking)
    db_session.flush()
    assignment = RideAssignment(
        booking_id=booking.id, driver_profile_id=driver.id, vehicle_id=vehicle.id,
        status=AssignmentStatus.ACCEPTED, starts_at=now - timedelta(minutes=5),
        ends_at=now + timedelta(minutes=45), accepted_by_user_id=driver_user.id,
    )
    db_session.add(assignment)
    db_session.flush()
    driver_token = client.post("/api/v1/auth/login", json={
        "email": driver_user.email, "password": "MobilitySecure!2026",
    }).json()["access_token"]
    return booking, driver, {"Authorization": f"Bearer {driver_token}"}


def activate(client, headers, booking_id, key=None):
    return client.post(
        "/api/v1/emergency/incidents",
        headers={**headers, "Idempotency-Key": key or f"sos-test-{uuid4()}"},
        json={
            "ride_type": "booking", "ride_id": str(booking_id),
            "incident_type": "medical assistance", "description": "Passenger requested help",
            "latitude": 37.71, "longitude": -122.41,
        },
    )


def test_passenger_sos_activation_is_idempotent_and_notifies_verified_consented_contact(client, db_session):
    passenger_headers, passenger_user_id = passenger(client)
    booking, driver, _driver_headers = active_ride(client, db_session, passenger_headers, passenger_user_id)
    admin = User(
        email=f"sos-admin-{uuid4()}@example.com", full_name="SOS Admin",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
    )
    admin.role_assignments.append(UserRoleAssignment(role=UserRole.ADMIN))
    db_session.add(admin)
    db_session.flush()
    contact_user = User(
        email=f"trusted-{uuid4()}@example.com", full_name="Trusted Person",
        phone_number=f"+1415555{uuid4().int % 10000:04d}",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
        email_verified_at=datetime.now(UTC), phone_verified_at=datetime.now(UTC),
    )
    db_session.add(contact_user)
    db_session.flush()
    db_session.add(TrustedContact(
        passenger_profile_id=db_session.scalar(select(PassengerProfile.id).where(
            PassengerProfile.user_id == passenger_user_id
        )),
        full_name="Trusted Person", phone_number=contact_user.phone_number,
        email=contact_user.email, priority=1, notify_on_emergency=True,
    ))
    opted_out = User(
        email=f"opted-out-{uuid4()}@example.com", full_name="Opted Out Contact",
        phone_number=f"+1415555{uuid4().int % 10000:04d}",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
        email_verified_at=datetime.now(UTC), phone_verified_at=datetime.now(UTC),
    )
    db_session.add(opted_out)
    db_session.flush()
    db_session.add(TrustedContact(
        passenger_profile_id=db_session.scalar(select(PassengerProfile.id).where(
            PassengerProfile.user_id == passenger_user_id
        )),
        full_name="Opted Out Contact", phone_number=opted_out.phone_number,
        email=opted_out.email, priority=2, notify_on_emergency=False,
    ))
    db_session.flush()

    key = f"sos-idem-{uuid4()}"
    first = activate(client, passenger_headers, booking.id, key)
    assert first.status_code == 201, first.text
    second = activate(client, passenger_headers, booking.id, key)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    assert first.json()["status"] == "active"
    assert first.json()["incident_reference"].startswith("SOS-")
    assert first.json()["driver_profile_id"] == str(driver.id)
    assert first.json()["latitude"] == pytest.approx(37.71)
    incident_id = first.json()["id"]
    second_booking, _second_driver, _ = active_ride(
        client, db_session, passenger_headers, passenger_user_id
    )
    distinct = activate(client, passenger_headers, second_booking.id, f"sos-distinct-{uuid4()}")
    assert distinct.status_code == 201, distinct.text
    assert distinct.json()["incident_reference"] != first.json()["incident_reference"]
    outbox = list(db_session.scalars(select(NotificationOutbox).where(
        NotificationOutbox.related_entity_id == incident_id,
        NotificationOutbox.event_type == "emergency.activated",
    )))
    assert sum(row.user_id == contact_user.id for row in outbox) == 1
    assert all(row.user_id != opted_out.id for row in outbox)
    assert sum(row.user_id == driver.user_id for row in outbox) == 1
    assert sum(row.user_id == admin.id for row in outbox) == 1
    assert all("latitude" not in row.message for row in outbox)
    contact_event = next(row for row in outbox if row.user_id == contact_user.id)
    assert process_outbox_row(db_session, contact_event.id) is True
    assert process_outbox_row(db_session, contact_event.id) is False
    delivered = db_session.scalars(select(Notification).where(
        Notification.event_key == contact_event.event_key
    )).all()
    assert len(delivered) == 1
    assert delivered[0].user_id == contact_user.id
    assert db_session.scalar(select(func.count()).select_from(EmergencyIncident).where(
        EmergencyIncident.idempotency_key == key
    )) == 1


def test_sos_rejects_non_owner_and_inactive_ride(client, db_session):
    owner_headers, owner_id = passenger(client)
    other_headers, _other_id = passenger(client, "Other Passenger")
    booking, _driver, _ = active_ride(client, db_session, owner_headers, owner_id)
    assert activate(client, other_headers, booking.id).status_code == 404
    booking.status = BookingStatus.REQUESTED
    db_session.flush()
    assert activate(client, owner_headers, booking.id).status_code == 409
    assert db_session.scalar(select(func.count()).select_from(EmergencyIncident)) == 0


def test_driver_scope_and_admin_incident_lifecycle_audit(client, db_session):
    passenger_headers, passenger_id = passenger(client)
    booking, driver, driver_headers = active_ride(client, db_session, passenger_headers, passenger_id)
    incident = activate(client, passenger_headers, booking.id).json()

    driver_list = client.get("/api/v1/drivers/me/emergency-incidents", headers=driver_headers)
    assert driver_list.status_code == 200
    assert driver_list.json()["total"] == 1
    assert driver_list.json()["items"][0]["id"] == incident["id"]

    unrelated_headers, unrelated_id = passenger(client, "Unrelated user")
    _other_booking, _other_driver, unrelated_driver_headers = active_ride(
        client, db_session, unrelated_headers, unrelated_id
    )
    assert client.get(
        "/api/v1/drivers/me/emergency-incidents", headers=unrelated_driver_headers
    ).json()["total"] == 0
    assert client.get(
        f"/api/v1/emergency/incidents/{incident['id']}", headers=unrelated_driver_headers
    ).status_code == 404
    assert client.get(f"/api/v1/emergency/incidents/{incident['id']}", headers=unrelated_headers).status_code == 404
    assert client.get(f"/api/v1/emergency/incidents/{incident['id']}", headers=driver_headers).status_code == 200
    ack = client.post(
        f"/api/v1/drivers/me/emergency-incidents/{incident['id']}/acknowledge",
        headers=driver_headers,
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["status"] == "acknowledged"
    driver_cannot_resolve = client.patch(
        f"/api/v1/admin/emergency/incidents/{incident['id']}/status",
        headers=driver_headers,
        json={"status": "resolved"},
    )
    assert driver_cannot_resolve.status_code == 403

    admin = User(
        email=f"sos-admin-{uuid4()}@example.com", full_name="SOS Admin",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
    )
    admin.role_assignments.append(UserRoleAssignment(role=UserRole.ADMIN))
    db_session.add(admin)
    db_session.flush()
    token = client.post("/api/v1/auth/login", json={
        "email": admin.email, "password": "MobilitySecure!2026",
    }).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/admin/emergency/incidents", headers=passenger_headers).status_code == 403
    detail = client.get(
        f"/api/v1/admin/emergency/incidents/{incident['id']}", headers=admin_headers
    )
    assert detail.status_code == 200, detail.text
    assert [event["status"] for event in detail.json()["status_history"]] == ["active", "acknowledged"]
    assert detail.json()["status_history"][1]["actor_user_id"] == str(driver.user_id)
    listed = client.get("/api/v1/admin/emergency/incidents?status=acknowledged&limit=10", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    resolved = client.patch(
        f"/api/v1/admin/emergency/incidents/{incident['id']}/status",
        headers=admin_headers,
        json={"status": "resolved", "reason": "Confirmed safe"},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    assert [event["status"] for event in resolved.json()["status_history"]] == ["active", "acknowledged", "resolved"]
    assert resolved.json()["status_history"][-1]["reason"] == "Confirmed safe"
    assert resolved.json()["status_history"][-1]["actor_user_id"] == str(admin.id)
    invalid = client.patch(
        f"/api/v1/admin/emergency/incidents/{incident['id']}/status",
        headers=admin_headers,
        json={"status": "active"},
    )
    assert invalid.status_code == 409


def test_idempotency_key_cannot_be_reused_for_different_ride(client, db_session):
    headers, passenger_id = passenger(client)
    first, _driver, _ = active_ride(client, db_session, headers, passenger_id)
    key = f"sos-other-ride-{uuid4()}"
    created = activate(client, headers, first.id, key)
    assert created.status_code == 201
    second, _driver2, _ = active_ride(client, db_session, headers, passenger_id)
    conflict = activate(client, headers, second.id, key)
    assert conflict.status_code == 409


def test_outbox_failure_rolls_back_incident_and_history(db_session, monkeypatch):
    passenger_user = User(
        email=f"rollback-sos-{uuid4()}@example.com", full_name="Rollback Passenger",
        phone_number=f"+1415555{uuid4().int % 10000:04d}",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
    )
    passenger_user.role_assignments.append(UserRoleAssignment(role=UserRole.PASSENGER))
    db_session.add(passenger_user)
    db_session.flush()
    profile = PassengerProfile(user_id=passenger_user.id)
    db_session.add(profile)
    db_session.flush()
    driver_user = User(
        email=f"rollback-driver-{uuid4()}@example.com", full_name="Rollback Driver",
        phone_number=f"+1415555{uuid4().int % 10000:04d}",
        password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE,
    )
    db_session.add(driver_user)
    db_session.flush()
    driver = DriverProfile(
        user_id=driver_user.id, licence_number=f"ROLL-{uuid4().hex[:10]}",
        licence_issuing_country="US", licence_expiry=(datetime.now(UTC) + timedelta(days=300)).date(),
        verification_status=VerificationStatus.VERIFIED,
        background_status=BackgroundCheckStatus.CLEARED,
    )
    db_session.add(driver)
    db_session.flush()
    vehicle = Vehicle(
        driver_profile_id=driver.id, registration_number=f"RB{uuid4().hex[:8].upper()}",
        registration_region="CA", make="Accessible", model="Van", seating_capacity=4,
        verification_status=VerificationStatus.VERIFIED,
    )
    ride = Booking(
        passenger_profile_id=profile.id, driver_profile_id=driver.id, vehicle=vehicle,
        status=BookingStatus.CONFIRMED, scheduled_at=datetime.now(UTC), pickup_label="A",
        pickup_location=WKTElement("POINT(-122.4 37.7)", srid=4326), dropoff_label="B",
        dropoff_location=WKTElement("POINT(-122.3 37.8)", srid=4326),
    )
    db_session.add(ride)
    db_session.flush()
    now = datetime.now(UTC)
    db_session.add(RideAssignment(
        booking_id=ride.id, driver_profile_id=driver.id, vehicle_id=vehicle.id,
        status=AssignmentStatus.ACCEPTED, starts_at=now - timedelta(minutes=1),
        ends_at=now + timedelta(minutes=30), accepted_by_user_id=driver_user.id,
    ))
    db_session.flush()
    key = f"sos-rollback-{uuid4()}"

    def fail_admin_enqueue(*args, **kwargs):
        raise RuntimeError("simulated outbox failure")

    monkeypatch.setattr(emergency_service, "enqueue_for_roles", fail_admin_enqueue)
    with pytest.raises(RuntimeError, match="simulated outbox failure"):
        emergency_service.activate_incident(
            db_session, passenger_user,
            EmergencyActivation(
                ride_type="booking", ride_id=ride.id, incident_type="assistance requested",
            ),
            key,
        )
    db_session.rollback()
    assert db_session.scalar(select(func.count()).select_from(EmergencyIncident).where(
        EmergencyIncident.idempotency_key == key
    )) == 0
    assert db_session.scalar(select(func.count()).select_from(EmergencyIncidentStatusEvent)) == 0
    assert db_session.scalar(select(func.count()).select_from(NotificationOutbox).where(
        NotificationOutbox.user_id == driver_user.id,
        NotificationOutbox.event_type == "emergency.activated",
    )) == 0
