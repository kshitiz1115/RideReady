from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.passwords import hash_password
from app.db.models import (
    AssignmentStatusEvent,
    Booking,
    DriverProfile,
    DriverQualification,
    NotificationOutbox,
    PassengerProfile,
    RideAssignment,
    RideOccurrence,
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
from app.db.session import SessionLocal


def _passenger(client):
    email = f"match-passenger-{uuid4()}@example.com"
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Matching Passenger", "email": email, "phone_number": f"+1415555{uuid4().int % 10**4:04d}",
        "password": "MobilitySecure!2026",
    })
    assert response.status_code == 201, response.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _admin(client, db_session):
    email = f"matching-admin-{uuid4()}@example.com"
    admin = User(email=email, full_name="Matching Admin", password_hash=hash_password("MobilitySecure!2026"), status=AccountStatus.ACTIVE)
    admin.role_assignments.append(UserRoleAssignment(role=UserRole.ADMIN))
    db_session.add(admin)
    db_session.flush()
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _driver(client, admin_headers, name: str, *, longitude: float, accessible: bool, ramp: bool = True, capabilities=None):
    email = f"matching-driver-{uuid4()}@example.com"
    phone = f"+1415555{uuid4().int % 10**4:04d}"
    created = client.post("/api/v1/auth/register", json={
        "full_name": name, "email": email, "phone_number": phone, "password": "MobilitySecure!2026",
    })
    assert created.status_code == 201, created.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    application = client.post("/api/v1/drivers/me/application", headers=headers, json={
        "legal_name": name, "address": "21 Main Street, Sample City", "date_of_birth": "1988-07-12",
        "licence_number": f"LIC-{uuid4().hex[:12]}", "licence_issuing_country": "US",
        "licence_expiry": (date.today() + timedelta(days=500)).isoformat(), "years_experience": 10,
        "emergency_contact_name": "Alex Contact", "emergency_contact_phone": "+14155550124",
    })
    assert application.status_code == 201, application.text
    profile_id = application.json()["id"]
    approved = client.post(f"/api/v1/admin/drivers/{profile_id}/review", headers=admin_headers,
                           json={"verification_status": "verified", "background_status": "cleared"})
    assert approved.status_code == 200, approved.text
    vehicle = client.post("/api/v1/drivers/me/vehicles", headers=headers, json={
        "registration_number": f"MM{uuid4().hex[:8].upper()}", "registration_region": "KA01",
        "make": "Access Motors", "model": "Transit", "model_year": 2023,
        "seating_capacity": 4, "wheelchair_accessible": accessible, "wheelchair_spaces": 1 if accessible else 0,
        "capabilities": (["wheelchair_ramp"] if accessible and ramp else []) + (capabilities or []),
    })
    assert vehicle.status_code == 201, vehicle.text
    decision = client.post(f"/api/v1/admin/vehicles/{vehicle.json()['id']}/review", headers=admin_headers,
                           json={"verification_status": "verified"})
    assert decision.status_code == 200, decision.text
    assert client.patch("/api/v1/drivers/me/availability", headers=headers,
                        json={"is_available": True}).status_code == 200
    location = client.patch("/api/v1/drivers/me/location", headers=headers,
                            json={"latitude": 37.78, "longitude": longitude})
    assert location.status_code == 204, location.text
    return headers, profile_id, vehicle.json()["id"]


def _booking(client, headers, when, requirements):
    return client.post("/api/v1/bookings", headers=headers, json={
        "pickup_label": "Home", "pickup": {"latitude": 37.78, "longitude": -122.42},
        "dropoff_label": "Clinic", "dropoff": {"latitude": 37.76, "longitude": -122.40},
        "scheduled_at": when.isoformat(), "passenger_count": 1,
        "accessibility_requirements": requirements,
    })


def test_accessibility_is_hard_filter_then_admin_assignment_and_driver_acceptance(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    _near_driver, near_id, _ = _driver(client, admin_headers, "Near but not accessible", longitude=-122.42, accessible=False)
    _near_no_ramp, no_ramp_id, _ = _driver(client, admin_headers, "Accessible but no ramp", longitude=-122.421, accessible=True, ramp=False)
    far_driver, far_id, far_vehicle = _driver(client, admin_headers, "Far and accessible", longitude=-122.40, accessible=True)
    scheduled = datetime.now(UTC) + timedelta(days=2)
    booking = _booking(client, passenger_headers, scheduled, [{"need": "wheelchair", "requires_ramp": True}])
    assert booking.status_code == 201, booking.text
    booking_id = booking.json()["id"]

    candidates = client.get(f"/api/v1/admin/bookings/{booking_id}/candidates", headers=admin_headers)
    assert candidates.status_code == 200, candidates.text
    assert [(item["driver_profile_id"], item["vehicle_id"]) for item in candidates.json()] == [(far_id, far_vehicle)]
    assert near_id not in {item["driver_profile_id"] for item in candidates.json()}
    assert no_ramp_id not in {item["driver_profile_id"] for item in candidates.json()}

    offer = client.post(f"/api/v1/admin/bookings/{booking_id}/offers", headers=admin_headers,
                        json={"driver_profile_id": far_id, "vehicle_id": far_vehicle})
    assert offer.status_code == 201, offer.text
    assignment_id = offer.json()["id"]
    assert client.get("/api/v1/drivers/me/assignment-offers", headers=far_driver).json()[0]["id"] == assignment_id
    accepted = client.post(f"/api/v1/drivers/me/assignments/{assignment_id}/accept", headers=far_driver)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert client.get("/api/v1/drivers/me/assignments", headers=far_driver).json()[0]["id"] == assignment_id
    assert client.get(f"/api/v1/bookings/{booking_id}/assignment", headers=passenger_headers).json()["status"] == "accepted"
    assert db_session.scalar(select(RideAssignment).where(RideAssignment.id == assignment_id)).status is AssignmentStatus.ACCEPTED
    passenger_id = db_session.scalar(select(PassengerProfile.user_id).where(PassengerProfile.id == db_session.scalar(select(Booking.passenger_profile_id).where(Booking.id == booking_id))))
    assert db_session.scalar(select(NotificationOutbox.id).where(
        NotificationOutbox.user_id == passenger_id,
        NotificationOutbox.event_type == "assignment.assigned",
    )) is not None

    overlapping = _booking(client, passenger_headers, scheduled + timedelta(minutes=30), [])
    assert overlapping.status_code == 201
    blocked = client.post(f"/api/v1/admin/bookings/{overlapping.json()['id']}/assign", headers=admin_headers,
                          json={"driver_profile_id": far_id, "vehicle_id": far_vehicle, "reason": "Test overlap rule"})
    assert blocked.status_code == 422
    second_booking = db_session.get(Booking, overlapping.json()["id"])
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(RideAssignment(
            booking_id=second_booking.id, driver_profile_id=far_id, vehicle_id=far_vehicle,
            status=AssignmentStatus.ACCEPTED, starts_at=scheduled + timedelta(minutes=30),
            ends_at=scheduled + timedelta(minutes=120),
        ))


def test_non_admin_cannot_inspect_candidates_and_driver_rejection_is_recorded(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(client, admin_headers, "Eligible driver", longitude=-122.42, accessible=True)
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=3), [])
    unauthorized = client.get(f"/api/v1/admin/bookings/{booking.json()['id']}/candidates", headers=driver_headers)
    assert unauthorized.status_code == 403
    offer = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/offers", headers=admin_headers,
                        json={"driver_profile_id": driver_id, "vehicle_id": vehicle_id})
    assert offer.status_code == 201
    assert client.get(f"/api/v1/bookings/{booking.json()['id']}/assignment", headers=passenger_headers).json()["status"] == "offered"
    assert client.post(f"/api/v1/drivers/me/assignments/{offer.json()['id']}/accept", headers=passenger_headers).status_code == 403
    rejected = client.post(f"/api/v1/drivers/me/assignments/{offer.json()['id']}/reject", headers=driver_headers,
                           json={"reason": "Not available for this trip"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert db_session.scalar(select(NotificationOutbox.id).where(
        NotificationOutbox.event_type == "assignment.offer_rejected",
    )) is not None
    assert rejected.json()["rejection_reason"] == "Not available for this trip"
    assert client.get(f"/api/v1/bookings/{booking.json()['id']}/assignment", headers=passenger_headers).json()["status"] is None
    other_passenger = _passenger(client)
    assert client.get(f"/api/v1/bookings/{booking.json()['id']}/assignment", headers=other_passenger).status_code == 404


def test_driver_assistance_skill_requires_admin_review_and_recurring_occurrence_matching(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(
        client, admin_headers, "Assistance trained driver", longitude=-122.42,
        accessible=False, capabilities=["transfer_assistance"],
    )
    starts = date.today() + timedelta(days=1)
    recurring = client.post("/api/v1/recurring-bookings", headers=passenger_headers, json={
        "frequency": "daily", "starts_on": starts.isoformat(), "ends_on": (starts + timedelta(days=2)).isoformat(),
        "local_time": "10:30:00", "timezone_name": "UTC", "pickup_label": "Home",
        "pickup": {"latitude": 37.78, "longitude": -122.42}, "dropoff_label": "Clinic",
        "dropoff": {"latitude": 37.76, "longitude": -122.40},
        "accessibility_requirements": [{"need": "transfer_assistance"}],
    })
    assert recurring.status_code == 201, recurring.text
    from app.services.bookings import generate_occurrences

    generate_occurrences(db_session, horizon_days=7)
    occurrence = db_session.scalar(select(RideOccurrence).where(
        RideOccurrence.recurring_booking_id == recurring.json()["id"]
    ).order_by(RideOccurrence.scheduled_at))
    assert occurrence is not None
    path = f"/api/v1/admin/ride-occurrences/{occurrence.id}/candidates"
    assert client.get(path, headers=admin_headers).json() == []
    granted = client.put(f"/api/v1/admin/drivers/{driver_id}/assistance-capabilities", headers=admin_headers,
                         json={"capabilities": ["transfer_assistance"]})
    assert granted.status_code == 200, granted.text
    candidates = client.get(path, headers=admin_headers)
    assert candidates.status_code == 200, candidates.text
    assert [(c["driver_profile_id"], c["vehicle_id"]) for c in candidates.json()] == [(driver_id, vehicle_id)]
    assert client.get(path, headers=driver_headers).status_code == 403


def test_account_availability_radius_and_capacity_are_hard_eligibility_filters(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(
        client, admin_headers, "Eligibility candidate", longitude=-122.42, accessible=False,
    )
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=4), [])
    booking_id = booking.json()["id"]
    path = f"/api/v1/admin/bookings/{booking_id}/candidates"
    assert client.get(path, headers=admin_headers).json()[0]["driver_profile_id"] == driver_id

    driver = db_session.scalar(select(DriverProfile).where(DriverProfile.id == driver_id))
    user = db_session.get(User, driver.user_id)
    driver.verification_status = VerificationStatus.PENDING
    db_session.flush()
    assert client.get(path, headers=admin_headers).json() == []
    driver.verification_status = VerificationStatus.VERIFIED
    vehicle = db_session.get(Vehicle, vehicle_id)
    vehicle.verification_status = VerificationStatus.PENDING
    db_session.flush()
    assert client.get(path, headers=admin_headers).json() == []
    vehicle.verification_status = VerificationStatus.VERIFIED
    driver.is_available = False
    db_session.flush()
    assert client.get(path, headers=admin_headers).json() == []
    driver.is_available = True
    user.status = AccountStatus.SUSPENDED
    db_session.flush()
    assert client.get(path, headers=admin_headers).json() == []
    user.status = AccountStatus.ACTIVE
    db_session.flush()

    vehicle = db_session.get(Vehicle, vehicle_id)
    vehicle.seating_capacity = 1
    db_session.flush()
    larger_booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=5), [])
    db_session.execute(
        Booking.__table__.update().where(Booking.id == larger_booking.json()["id"]).values(passenger_count=2)
    )
    db_session.flush()
    assert client.get(f"/api/v1/admin/bookings/{larger_booking.json()['id']}/candidates", headers=admin_headers).json() == []

    vehicle.seating_capacity = 4
    db_session.flush()
    assert len(client.get(f"/api/v1/admin/bookings/{larger_booking.json()['id']}/candidates", headers=admin_headers).json()) == 1
    moved = client.patch("/api/v1/drivers/me/location", headers=driver_headers,
                         json={"latitude": 37.78, "longitude": -119.0})
    assert moved.status_code == 204
    assert client.get(f"/api/v1/admin/bookings/{larger_booking.json()['id']}/candidates", headers=admin_headers).json() == []


def test_missing_pending_and_rejected_qualifications_block_matching(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(
        client, admin_headers, "Qualification candidate", longitude=-122.42, accessible=True,
        capabilities=["transfer_assistance"],
    )
    scheduled = datetime.now(UTC) + timedelta(days=5)
    booking = _booking(
        client,
        passenger_headers,
        scheduled,
        [{"need": "transfer_assistance", "required_qualifications": ["transfer_assistance"]}],
    )
    assert booking.status_code == 201
    path = f"/api/v1/admin/bookings/{booking.json()['id']}/candidates"
    assert client.get(path, headers=admin_headers).json() == []

    submitted = client.post(
        "/api/v1/drivers/me/qualifications",
        headers=driver_headers,
        json={"qualification_type": "transfer_assistance", "description": "Platform-reviewed transfer assistance capability"},
    )
    assert submitted.status_code == 201, submitted.text
    qualification_id = submitted.json()["id"]
    assert client.get(path, headers=admin_headers).json() == []

    rejected = client.post(
        f"/api/v1/admin/qualifications/{qualification_id}/review",
        headers=admin_headers,
        json={"status": "rejected", "reason": "Supporting evidence was not sufficient"},
    )
    assert rejected.status_code == 200
    assert client.get(path, headers=admin_headers).json() == []

    approved = client.post(
        f"/api/v1/admin/qualifications/{qualification_id}/review",
        headers=admin_headers,
        json={"status": "verified"},
    )
    assert approved.status_code == 200
    history = approved.json()["review_history"]
    assert [entry["status"] for entry in history] == ["rejected", "verified"]
    granted = client.put(
        f"/api/v1/admin/drivers/{driver_id}/assistance-capabilities",
        headers=admin_headers,
        json={"capabilities": ["transfer_assistance"]},
    )
    assert granted.status_code == 200
    candidates = client.get(path, headers=admin_headers)
    assert candidates.status_code == 200
    assert [(item["driver_profile_id"], item["vehicle_id"]) for item in candidates.json()] == [(driver_id, vehicle_id)]
    qualification = db_session.query(DriverQualification).filter_by(
        driver_profile_id=UUID(driver_id),
    ).one()
    qualification.expires_at = scheduled.date() - timedelta(days=1)
    db_session.commit()
    assert client.get(path, headers=admin_headers).json() == []
    diagnostics = client.get(
        f"/api/v1/admin/bookings/{booking.json()['id']}/candidate-results",
        headers=admin_headers,
    )
    assert diagnostics.status_code == 200
    result = next(item for item in diagnostics.json() if item["driver_profile_id"] == driver_id)
    assert "required_qualification_expired:transfer_assistance" in result["exclusion_reasons"]
    qualification.expires_at = scheduled.date() + timedelta(days=1)
    qualification.status = VerificationStatus.EXPIRED
    db_session.commit()
    assert client.get(path, headers=admin_headers).json() == []
    qualification.status = VerificationStatus.VERIFIED
    db_session.commit()
    assert len(client.get(path, headers=admin_headers).json()) == 1


def test_optional_approved_qualification_improves_rank_without_excluding_candidates(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    _first_driver, first_id, _ = _driver(
        client, admin_headers, "No optional qualification", longitude=-122.42, accessible=False,
    )
    second_driver, second_id, _ = _driver(
        client, admin_headers, "Optional qualification", longitude=-122.42, accessible=False,
    )
    when = datetime.now(UTC) + timedelta(days=7)
    booking = _booking(client, passenger_headers, when, [])
    assert booking.status_code == 201, booking.text

    assert client.post(
        "/api/v1/drivers/me/qualifications",
        headers=passenger_headers,
        json={"qualification_type": "senior_friendly_assistance", "description": "Passenger must not submit"},
    ).status_code == 403
    submitted = client.post(
        "/api/v1/drivers/me/qualifications",
        headers=second_driver,
        json={"qualification_type": "senior_friendly_assistance", "description": "Optional senior-friendly assistance"},
    )
    assert submitted.status_code == 201, submitted.text
    qualification_id = submitted.json()["id"]
    assert client.post(
        f"/api/v1/admin/qualifications/{qualification_id}/review",
        headers=second_driver,
        json={"status": "verified"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/admin/qualifications/{qualification_id}/review",
        headers=admin_headers,
        json={"status": "verified"},
    ).status_code == 200

    candidates = client.get(
        f"/api/v1/admin/bookings/{booking.json()['id']}/candidates",
        headers=admin_headers,
    )
    assert candidates.status_code == 200, candidates.text
    by_driver = {item["driver_profile_id"]: item for item in candidates.json()}
    assert set(by_driver) == {first_id, second_id}
    assert by_driver[second_id]["score"] > by_driver[first_id]["score"]
    assert by_driver[second_id]["breakdown"]["qualification_score"] > 0


def test_driver_offer_contains_only_operational_accessibility_details(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(
        client,
        admin_headers,
        "Operational details driver",
        longitude=-122.42,
        accessible=False,
        capabilities=["transfer_assistance"],
    )
    granted = client.put(
        f"/api/v1/admin/drivers/{driver_id}/assistance-capabilities",
        headers=admin_headers,
        json={"capabilities": ["transfer_assistance"]},
    )
    assert granted.status_code == 200, granted.text
    profile = client.patch(
        "/api/v1/users/me/passenger-profile",
        headers=passenger_headers,
        json={"accessibility_requirements": [{
            "need": "transfer_assistance",
            "requires_transfer_assistance": True,
            "notes": "Private passenger context must not be sent to a driver.",
        }]},
    )
    assert profile.status_code == 200, profile.text
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=8), [])
    assert booking.status_code == 201, booking.text
    offered = client.post(
        f"/api/v1/admin/bookings/{booking.json()['id']}/offers",
        headers=admin_headers,
        json={"driver_profile_id": driver_id, "vehicle_id": vehicle_id},
    )
    assert offered.status_code == 201, offered.text
    driver_offers = client.get("/api/v1/drivers/me/assignment-offers", headers=driver_headers)
    assert driver_offers.status_code == 200, driver_offers.text
    operation = driver_offers.json()[0]
    assert operation["accessibility_requirements"] == [{
        "need": "transfer_assistance",
        "requires_wheelchair_access": False,
        "requires_ramp": False,
        "requires_lift": False,
        "requires_wheelchair_securement": False,
        "requires_step_free_entry": False,
        "requires_assisted_entry": False,
        "requires_transfer_assistance": True,
        "requires_extra_luggage_space": False,
        "requires_oxygen_storage": False,
        "required_capabilities": [],
    }]
    assert "special_assistance_instructions" not in operation
    assert "notes" not in operation


def test_non_vehicle_assistance_needs_do_not_exclude_eligible_drivers(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    _driver_headers, driver_id, _vehicle_id = _driver(
        client,
        admin_headers,
        "Standard assistance driver",
        longitude=-122.42,
        accessible=False,
    )
    booking = _booking(
        client,
        passenger_headers,
        datetime.now(UTC) + timedelta(days=9),
        [{"need": need} for need in ("walker", "cane_or_crutches", "extra_time")],
    )
    assert booking.status_code == 201, booking.text
    candidates = client.get(
        f"/api/v1/admin/bookings/{booking.json()['id']}/candidates",
        headers=admin_headers,
    )
    assert candidates.status_code == 200, candidates.text
    assert [candidate["driver_profile_id"] for candidate in candidates.json()] == [driver_id]


def test_offer_expiration_and_admin_reassignment_preserve_history(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    first_driver, first_id, first_vehicle = _driver(
        client, admin_headers, "First driver", longitude=-122.42, accessible=False,
    )
    second_driver, second_id, second_vehicle = _driver(
        client, admin_headers, "Second driver", longitude=-122.41, accessible=False,
    )
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=6), [])
    offered = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/offers", headers=admin_headers,
                          json={"driver_profile_id": first_id, "vehicle_id": first_vehicle})
    assert offered.status_code == 201, offered.text
    assignment = db_session.get(RideAssignment, offered.json()["id"])
    assignment.offer_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.flush()
    expired = client.post(f"/api/v1/drivers/me/assignments/{assignment.id}/accept", headers=first_driver)
    assert expired.status_code == 410
    assert db_session.get(RideAssignment, assignment.id).status is AssignmentStatus.EXPIRED

    accepted = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/assign", headers=admin_headers,
                           json={"driver_profile_id": first_id, "vehicle_id": first_vehicle, "reason": "Original allocation"})
    assert accepted.status_code == 201, accepted.text
    replacement = client.post(f"/api/v1/admin/assignments/{accepted.json()['id']}/reassign", headers=admin_headers,
                              json={"driver_profile_id": second_id, "vehicle_id": second_vehicle,
                                    "reason": "Driver requested replacement"})
    assert replacement.status_code == 201, replacement.text
    assert db_session.get(RideAssignment, accepted.json()["id"]).status is AssignmentStatus.REASSIGNMENT_REQUIRED
    assert replacement.json()["status"] == "offered"
    events = list(db_session.scalars(select(AssignmentStatusEvent).where(
        AssignmentStatusEvent.assignment_id == accepted.json()["id"]
    ).order_by(AssignmentStatusEvent.created_at)))
    assert [event.status for event in events] == [AssignmentStatus.ACCEPTED, AssignmentStatus.REASSIGNMENT_REQUIRED]
    assert events[-1].actor_user_id is not None
    assert events[-1].reason == "Driver requested replacement"

    accepted_replacement = client.post(
        f"/api/v1/drivers/me/assignments/{replacement.json()['id']}/accept",
        headers=second_driver,
    )
    assert accepted_replacement.status_code == 200, accepted_replacement.text
    reassignment_event = db_session.scalar(select(NotificationOutbox).where(
        NotificationOutbox.event_type == "assignment.reassigned",
        NotificationOutbox.related_entity_id == UUID(booking.json()["id"]),
    ))
    assert reassignment_event is not None
    assert reassignment_event.title == "Driver reassigned"


def test_passenger_tracking_includes_safe_driver_vehicle_and_history(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(
        client, admin_headers, "Public Driver Name", longitude=-122.42, accessible=True,
    )
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=3), [])
    booking_id = booking.json()["id"]
    offer = client.post(f"/api/v1/admin/bookings/{booking_id}/offers", headers=admin_headers,
                        json={"driver_profile_id": driver_id, "vehicle_id": vehicle_id})
    assert offer.status_code == 201, offer.text
    accepted = client.post(f"/api/v1/drivers/me/assignments/{offer.json()['id']}/accept", headers=driver_headers)
    assert accepted.status_code == 200, accepted.text

    tracking = client.get(f"/api/v1/bookings/{booking_id}/assignments", headers=passenger_headers)
    assert tracking.status_code == 200, tracking.text
    data = tracking.json()
    assert data["tracking_status"] == "assigned"
    assert data["timezone_name"] == "UTC"
    assert data["current_assignment"]["driver"]["display_name"] == "Public Driver Name"
    assert data["current_assignment"]["vehicle"]["vehicle_id"] == vehicle_id
    assert data["current_assignment"]["pickup"] == {"latitude": 37.78, "longitude": -122.42}
    assert [event["status"] for event in data["current_assignment"]["status_history"]] == ["offered", "accepted"]
    assert "score" not in data["current_assignment"]
    assert "ranking_breakdown" not in data["current_assignment"]
    assert "phone_number" not in data["current_assignment"]["driver"]
    assert "review_feedback" not in data["current_assignment"]["vehicle"]

    details = client.get(f"/api/v1/bookings/{booking_id}/assignments/{offer.json()['id']}", headers=passenger_headers)
    assert details.status_code == 200
    assert details.json()["id"] == offer.json()["id"]
    other_passenger = _passenger(client)
    assert client.get(f"/api/v1/bookings/{booking_id}/assignments", headers=other_passenger).status_code == 404
    assert client.get(f"/api/v1/bookings/{booking_id}/assignments/{offer.json()['id']}", headers=other_passenger).status_code == 404


def test_unassigned_tracking_and_admin_queue_explain_candidate_exclusion(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    _driver_headers, driver_id, _vehicle_id = _driver(
        client, admin_headers, "Eligible Driver", longitude=-122.42, accessible=True,
    )
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=4), [
        {"need": "wheelchair", "requires_ramp": True},
    ])
    booking_id = booking.json()["id"]
    unassigned = client.get(f"/api/v1/bookings/{booking_id}/assignment", headers=passenger_headers)
    assert unassigned.status_code == 200
    assert unassigned.json()["status"] is None
    assert unassigned.json()["tracking_status"] == "unassigned"
    assert "No driver has been assigned" in unassigned.json()["message"]

    queue = client.get("/api/v1/admin/matching-queue", headers=admin_headers)
    assert queue.status_code == 200, queue.text
    queued = next(item for item in queue.json() if item["booking_id"] == booking_id)
    assert queued["eligible_candidate_count"] == 1
    assert queued["matching_outcome"] == "eligible_candidates_available"
    assert client.get("/api/v1/admin/matching-queue", headers=passenger_headers).status_code == 403

    driver = db_session.get(DriverProfile, driver_id)
    vehicle = db_session.get(Vehicle, driver.vehicles[0].id)
    vehicle.wheelchair_accessible = False
    vehicle.wheelchair_spaces = 0
    db_session.flush()
    results = client.get(f"/api/v1/admin/bookings/{booking_id}/candidate-results", headers=admin_headers)
    assert results.status_code == 200, results.text
    rejected = next(item for item in results.json() if item["driver_profile_id"] == driver_id)
    assert rejected["eligible"] is False
    assert "wheelchair_access_not_available" in rejected["exclusion_reasons"]
    manual = client.post(f"/api/v1/admin/bookings/{booking_id}/assign", headers=admin_headers, json={
        "driver_profile_id": driver_id, "vehicle_id": str(vehicle.id), "reason": "Attempt bypass of access rule",
    })
    assert manual.status_code == 422


def test_cancelled_booking_keeps_assignment_and_transition_history(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, vehicle_id = _driver(
        client, admin_headers, "Ride Cancellation Driver", longitude=-122.42, accessible=True,
    )
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=4), [])
    offer = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/offers", headers=admin_headers,
                        json={"driver_profile_id": driver_id, "vehicle_id": vehicle_id})
    assert offer.status_code == 201
    accepted = client.post(f"/api/v1/drivers/me/assignments/{offer.json()['id']}/accept", headers=driver_headers)
    assert accepted.status_code == 200
    cancelled = client.post(f"/api/v1/bookings/{booking.json()['id']}/cancel", headers=passenger_headers,
                            json={"reason": "Passenger plans changed"})
    assert cancelled.status_code == 200, cancelled.text
    tracking = client.get(f"/api/v1/bookings/{booking.json()['id']}/assignment", headers=passenger_headers)
    assert tracking.status_code == 200
    data = tracking.json()
    assert data["tracking_status"] == "cancelled"
    assert data["current_assignment"]["status"] == "cancelled"
    assert data["current_assignment"]["driver"]["display_name"] == "Ride Cancellation Driver"
    assert [event["status"] for event in data["current_assignment"]["status_history"]] == [
        "offered", "accepted", "cancelled",
    ]
    assert db_session.get(RideAssignment, offer.json()["id"]) is not None


def test_manual_assignment_records_actor_reason_and_rejects_unapproved_driver(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    _driver_headers, driver_id, vehicle_id = _driver(
        client, admin_headers, "Approval Required", longitude=-122.42, accessible=True,
    )
    profile = db_session.get(DriverProfile, driver_id)
    profile.verification_status = VerificationStatus.PENDING
    db_session.flush()
    booking = _booking(client, passenger_headers, datetime.now(UTC) + timedelta(days=5), [])
    rejected = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/assign", headers=admin_headers, json={
        "driver_profile_id": driver_id, "vehicle_id": vehicle_id, "reason": "Manual request",
    })
    assert rejected.status_code == 422
    profile.verification_status = VerificationStatus.VERIFIED
    vehicle = db_session.scalar(select(Vehicle).where(Vehicle.id == vehicle_id))
    vehicle.verification_status = VerificationStatus.PENDING
    db_session.flush()
    rejected_vehicle = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/assign", headers=admin_headers, json={
        "driver_profile_id": driver_id, "vehicle_id": vehicle_id, "reason": "Unapproved vehicle request",
    })
    assert rejected_vehicle.status_code == 422
    vehicle.verification_status = VerificationStatus.VERIFIED
    db_session.flush()
    assigned = client.post(f"/api/v1/admin/bookings/{booking.json()['id']}/assign", headers=admin_headers, json={
        "driver_profile_id": driver_id, "vehicle_id": vehicle_id, "reason": "Approved operational override",
    })
    assert assigned.status_code == 201, assigned.text
    event = db_session.scalar(select(AssignmentStatusEvent).where(
        AssignmentStatusEvent.assignment_id == assigned.json()["id"]
    ))
    assert event.status is AssignmentStatus.ACCEPTED
    assert event.actor_user_id is not None
    assert event.reason == "Approved operational override"
    assert assigned.json()["created_by_user_id"] == str(event.actor_user_id)


def test_driver_assignment_detail_is_owned_and_occurrence_assignment_is_independent(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    first_headers, first_id, first_vehicle = _driver(
        client, admin_headers, "Occurrence Driver", longitude=-122.42, accessible=True,
    )
    second_headers, _second_id, _second_vehicle = _driver(
        client, admin_headers, "Other Driver", longitude=-122.41, accessible=True,
    )
    starts = date.today() + timedelta(days=2)
    recurring = client.post("/api/v1/recurring-bookings", headers=passenger_headers, json={
        "frequency": "daily", "starts_on": starts.isoformat(), "ends_on": (starts + timedelta(days=1)).isoformat(),
        "local_time": "10:30:00", "timezone_name": "Asia/Kolkata", "pickup_label": "Home",
        "pickup": {"latitude": 37.78, "longitude": -122.42}, "dropoff_label": "Clinic",
        "dropoff": {"latitude": 37.76, "longitude": -122.40},
    })
    assert recurring.status_code == 201, recurring.text
    from app.services.bookings import generate_occurrences

    generate_occurrences(db_session, horizon_days=7)
    occurrences = client.get(f"/api/v1/recurring-bookings/{recurring.json()['id']}/occurrences", headers=passenger_headers)
    assert occurrences.status_code == 200 and occurrences.json()
    occurrence_id = occurrences.json()[0]["id"]
    assigned = client.post(f"/api/v1/admin/ride-occurrences/{occurrence_id}/assign", headers=admin_headers, json={
        "driver_profile_id": first_id, "vehicle_id": first_vehicle, "reason": "Approved recurring occurrence allocation",
    })
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["ride_occurrence_id"] == occurrence_id
    assert assigned.json()["booking_id"] is None
    passenger_view = client.get(f"/api/v1/ride-occurrences/{occurrence_id}/assignment", headers=passenger_headers)
    assert passenger_view.status_code == 200
    assert passenger_view.json()["timezone_name"] == "Asia/Kolkata"
    assert passenger_view.json()["tracking_status"] == "assigned"
    assert client.get(f"/api/v1/drivers/me/assignments/{assigned.json()['id']}", headers=first_headers).status_code == 200
    assert client.get(f"/api/v1/drivers/me/assignments/{assigned.json()['id']}", headers=second_headers).status_code == 404


def test_weekly_availability_is_checked_in_driver_timezone_for_full_ride_interval(client, db_session):
    admin_headers = _admin(client, db_session)
    passenger_headers = _passenger(client)
    driver_headers, driver_id, _vehicle_id = _driver(
        client, admin_headers, "Scheduled driver", longitude=-122.42, accessible=False,
    )
    zone = ZoneInfo("Asia/Kolkata")
    local_pickup = datetime.combine(date.today() + timedelta(days=4), datetime.min.time()).replace(
        hour=10, tzinfo=zone
    )
    booking = _booking(client, passenger_headers, local_pickup.astimezone(UTC), [])
    assert booking.status_code == 201
    path = f"/api/v1/admin/bookings/{booking.json()['id']}/candidates"
    local_end = local_pickup + timedelta(minutes=90)
    schedule_path = "/api/v1/drivers/me/availability/schedule?timezone_name=Asia%2FKolkata"
    fits = client.put(schedule_path, headers=driver_headers, json=[{
        "weekday": local_pickup.weekday(), "start_time": "09:45:00", "end_time": "12:00:00",
    }])
    assert fits.status_code == 200, fits.text
    db_session.expire_all()
    assert client.get(path, headers=admin_headers).json()[0]["driver_profile_id"] == driver_id
    too_short = client.put(schedule_path, headers=driver_headers, json=[{
        "weekday": local_pickup.weekday(), "start_time": "09:45:00",
        "end_time": (local_end - timedelta(minutes=1)).time().isoformat(),
    }])
    assert too_short.status_code == 200, too_short.text
    db_session.expire_all()
    assert client.get(path, headers=admin_headers).json() == []


def test_postgres_exclusion_constraint_serializes_simultaneous_overlapping_assignments(db_session):
    """Independent PostgreSQL transactions cannot reserve one driver/vehicle concurrently."""
    suffix = uuid4().hex
    user_ids = [uuid4(), uuid4()]
    passenger_id, driver_id, vehicle_id = uuid4(), uuid4(), uuid4()
    booking_ids = [uuid4(), uuid4()]
    start = datetime.now(UTC) + timedelta(days=7)
    try:
        with SessionLocal() as seed:
            passenger_user = User(
                id=user_ids[0], email=f"concurrency-passenger-{suffix}@example.com",
                full_name="Concurrency Passenger", password_hash="not-used", status=AccountStatus.ACTIVE,
            )
            driver_user = User(
                id=user_ids[1], email=f"concurrency-driver-{suffix}@example.com",
                full_name="Concurrency Driver", password_hash="not-used", status=AccountStatus.ACTIVE,
            )
            driver_user.role_assignments.append(UserRoleAssignment(role=UserRole.DRIVER))
            profile = DriverProfile(
                id=driver_id, user=driver_user, licence_number=f"TEST-{suffix[:12]}",
                licence_issuing_country="US", licence_expiry=date.today() + timedelta(days=365),
                verification_status=VerificationStatus.VERIFIED,
                background_status=BackgroundCheckStatus.CLEARED, is_available=True,
            )
            passenger = PassengerProfile(id=passenger_id, user=passenger_user)
            vehicle = Vehicle(
                id=vehicle_id, registration_number=f"T{suffix[:10].upper()}", registration_region="TST",
                make="Test", model="Concurrent", seating_capacity=4,
                verification_status=VerificationStatus.VERIFIED, is_active=True, driver_profile=profile,
            )
            seed.add_all([passenger_user, driver_user, passenger, profile, vehicle])
            for booking_id in booking_ids:
                seed.add(Booking(
                    id=booking_id, passenger_profile_id=passenger_id, status=BookingStatus.REQUESTED,
                    scheduled_at=start, pickup_label="Test pickup",
                    pickup_location=WKTElement("POINT(-122.42 37.78)", srid=4326),
                    dropoff_label="Test dropoff",
                    dropoff_location=WKTElement("POINT(-122.40 37.76)", srid=4326), passenger_count=1,
                ))
            seed.commit()

        barrier = Barrier(2)

        def reserve(booking_id):
            with SessionLocal() as session:
                try:
                    with session.begin():
                        session.add(RideAssignment(
                            booking_id=booking_id, driver_profile_id=driver_id, vehicle_id=vehicle_id,
                            status=AssignmentStatus.ACCEPTED, starts_at=start,
                            ends_at=start + timedelta(minutes=90),
                        ))
                        barrier.wait(timeout=10)
                        session.flush()
                    return True
                except IntegrityError:
                    session.rollback()
                    return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(reserve, booking_ids))
        assert sorted(outcomes) == [False, True]
    finally:
        with SessionLocal() as cleanup:
            cleanup.query(RideAssignment).filter(RideAssignment.booking_id.in_(booking_ids)).delete(synchronize_session=False)
            cleanup.query(Booking).filter(Booking.id.in_(booking_ids)).delete(synchronize_session=False)
            cleanup.query(Vehicle).filter(Vehicle.id == vehicle_id).delete(synchronize_session=False)
            cleanup.query(DriverProfile).filter(DriverProfile.id == driver_id).delete(synchronize_session=False)
            cleanup.query(PassengerProfile).filter(PassengerProfile.id == passenger_id).delete(synchronize_session=False)
            cleanup.query(UserRoleAssignment).filter(UserRoleAssignment.user_id.in_(user_ids)).delete(synchronize_session=False)
            cleanup.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
            cleanup.commit()
