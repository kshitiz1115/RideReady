from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.db.models import RecurringBooking, RideOccurrence
from app.services.bookings import generate_occurrences, occurrence_datetime


def create_passenger(client, email="booking-passenger@example.com", phone="+14155550121"):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Booking Passenger",
            "email": email,
            "phone_number": phone,
            "password": "MobilitySecure!2026",
        },
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"}
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, response.json()[
        "passenger_profile"
    ]


def booking_payload(scheduled=None):
    return {
        "pickup_label": "Home",
        "pickup": {"latitude": 37.78, "longitude": -122.42},
        "dropoff_label": "Clinic",
        "dropoff": {"latitude": 37.76, "longitude": -122.40},
        "scheduled_at": (scheduled or datetime.now(UTC) + timedelta(days=2)).isoformat(),
        "passenger_count": 1,
        "accessibility_requirements": [{"need": "wheelchair"}],
    }


def create_recurring_schedule(client, headers):
    start = date.today() + timedelta(days=1)
    return client.post(
        "/api/v1/recurring-bookings",
        json={
            "frequency": "daily",
            "starts_on": start.isoformat(),
            "ends_on": (start + timedelta(days=3)).isoformat(),
            "local_time": "11:00:00",
            "timezone_name": "UTC",
            "pickup_label": "Home",
            "pickup": {"latitude": 10, "longitude": 20},
            "dropoff_label": "Clinic",
            "dropoff": {"latitude": 11, "longitude": 21},
        },
        headers=headers,
    )


def test_booking_create_retrieve_ownership_and_validation(client):
    headers, _ = create_passenger(client)
    created = client.post("/api/v1/bookings", json=booking_payload(), headers=headers)
    assert created.status_code == 201, created.text
    data = created.json()
    assert data["status"] == "requested" and data["pickup"]["longitude"] == -122.42
    assert client.get(f"/api/v1/bookings/{data['id']}", headers=headers).status_code == 200
    assert (
        client.post(
            "/api/v1/bookings", json=booking_payload() | {"passenger_count": 13}, headers=headers
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/bookings",
            json=booking_payload() | {"pickup": {"latitude": 91, "longitude": 0}},
            headers=headers,
        ).status_code
        == 422
    )
    other_headers, _ = create_passenger(client, "other-booking@example.com", "+14155550122")
    assert client.get(f"/api/v1/bookings/{data['id']}", headers=other_headers).status_code == 404


def test_child_interface_mode_blocks_independent_booking_creation(client):
    headers, _ = create_passenger(client, "child-mode@example.com", "+14155550124")
    changed = client.patch(
        "/api/v1/users/me/passenger-profile",
        json={"interface_mode": "child"},
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    blocked = client.post("/api/v1/bookings", json=booking_payload(), headers=headers)
    assert blocked.status_code == 403
    assert "Independent booking" in blocked.text


def test_guardian_can_create_child_booking_and_direct_child_booking_remains_blocked(client):
    child_headers, _child_profile = create_passenger(client, "phase13-child@example.com", "+14155550125")
    guardian_headers, _guardian_profile = create_passenger(client, "phase13-guardian@example.com", "+14155550126")
    child_patch = client.patch(
        "/api/v1/users/me/passenger-profile",
        json={"interface_mode": "child"},
        headers=child_headers,
    )
    assert child_patch.status_code == 200
    request = client.post(
        "/api/v1/caregiver-relationships",
        json={"caregiver_email": "phase13-guardian@example.com", "permission_level": "manage_bookings"},
        headers=child_headers,
    )
    assert request.status_code == 201, request.text
    relationship_id = request.json()["id"]
    decision = client.post(
        f"/api/v1/caregiver-relationships/{relationship_id}/decision",
        json={"approve": True},
        headers=guardian_headers,
    )
    assert decision.status_code == 200, decision.text
    child_me = client.get("/api/v1/users/me", headers=child_headers)
    assert child_me.status_code == 200
    child_user_id = child_me.json()["id"]
    guardian_booking = client.post(
        f"/api/v1/guardian/child-profiles/{child_user_id}/bookings",
        json=booking_payload(),
        headers=guardian_headers,
    )
    assert guardian_booking.status_code == 201, guardian_booking.text
    guardian_me = client.get("/api/v1/users/me", headers=guardian_headers)
    assert guardian_booking.json()["created_by_user_id"] == guardian_me.json()["id"]
    adult_headers, _adult_profile = create_passenger(client, "phase13-adult@example.com", "+14155550130")
    adult_relationship = client.post(
        "/api/v1/caregiver-relationships",
        json={"caregiver_email": "phase13-guardian@example.com", "permission_level": "manage_bookings"},
        headers=adult_headers,
    )
    assert adult_relationship.status_code == 201
    assert client.post(
        f"/api/v1/caregiver-relationships/{adult_relationship.json()['id']}/decision",
        json={"approve": True},
        headers=guardian_headers,
    ).status_code == 200
    guardian_children = client.get("/api/v1/users/me/caregiver-children", headers=guardian_headers)
    assert guardian_children.status_code == 200, guardian_children.text
    assert [item["child_user_id"] for item in guardian_children.json()] == [child_user_id]
    child_bookings = client.get(
        f"/api/v1/guardian/child-profiles/{child_user_id}/bookings",
        headers=guardian_headers,
    )
    assert child_bookings.status_code == 200
    assert any(item["id"] == guardian_booking.json()["id"] for item in child_bookings.json())
    own_child_bookings = client.get("/api/v1/bookings", headers=child_headers)
    assert any(item["id"] == guardian_booking.json()["id"] for item in own_child_bookings.json())

    unrelated_headers, _ = create_passenger(client, "phase13-unrelated@example.com", "+14155550127")
    assert client.get("/api/v1/users/me/caregiver-children", headers=unrelated_headers).json() == []
    assert client.get(
        f"/api/v1/users/{child_user_id}/passenger-profile", headers=unrelated_headers
    ).status_code == 404
    assert client.get(
        f"/api/v1/guardian/child-profiles/{child_user_id}/bookings",
        headers=unrelated_headers,
    ).status_code == 404
    assert client.post(
        f"/api/v1/guardian/child-profiles/{child_user_id}/bookings",
        json=booking_payload(),
        headers=unrelated_headers,
    ).status_code == 404
    assert client.post(
        f"/api/v1/bookings/{guardian_booking.json()['id']}/cancel",
        json={"reason": "Not authorized"},
        headers=child_headers,
    ).status_code == 403
    assert client.post(
        f"/api/v1/guardian/child-profiles/{child_user_id}/bookings/{guardian_booking.json()['id']}/cancel",
        json={"reason": "Guardian cancelled"},
        headers=guardian_headers,
    ).status_code == 200


def test_child_cannot_change_managed_profile_or_mutate_recurring_occurrences(client, db_session):
    child_headers, _ = create_passenger(client, "phase13-child-lock@example.com", "+14155550128")
    guardian_headers, _ = create_passenger(client, "phase13-guardian-lock@example.com", "+14155550129")
    child_me = client.get("/api/v1/users/me", headers=child_headers).json()
    child_user_id = child_me["id"]
    assert client.patch(
        "/api/v1/users/me/passenger-profile",
        json={"interface_mode": "child"},
        headers=child_headers,
    ).status_code == 200

    relationship = client.post(
        "/api/v1/caregiver-relationships",
        json={"caregiver_email": "phase13-guardian-lock@example.com", "permission_level": "full"},
        headers=child_headers,
    ).json()
    assert client.post(
        f"/api/v1/caregiver-relationships/{relationship['id']}/decision",
        json={"approve": True},
        headers=guardian_headers,
    ).status_code == 200

    assert client.patch(
        "/api/v1/users/me/passenger-profile",
        json={"assistance_instructions": "Self-managed change"},
        headers=child_headers,
    ).status_code == 403
    guardian_profile_update = client.patch(
        f"/api/v1/users/{child_user_id}/passenger-profile",
        json={"assistance_instructions": "Please allow boarding time."},
        headers=guardian_headers,
    )
    assert guardian_profile_update.status_code == 200, guardian_profile_update.text

    start = date.today() + timedelta(days=1)
    recurring_payload = {
        "frequency": "daily",
        "starts_on": start.isoformat(),
        "ends_on": (start + timedelta(days=2)).isoformat(),
        "local_time": "11:00:00",
        "timezone_name": "UTC",
        "pickup_label": "Home",
        "pickup": {"latitude": 10, "longitude": 20},
        "dropoff_label": "School",
        "dropoff": {"latitude": 11, "longitude": 21},
    }
    assert client.post(
        "/api/v1/recurring-bookings", json=recurring_payload, headers=child_headers
    ).status_code == 403
    created = client.post(
        f"/api/v1/guardian/child-profiles/{child_user_id}/recurring-bookings",
        json=recurring_payload,
        headers=guardian_headers,
    )
    assert created.status_code == 201, created.text
    assert generate_occurrences(db_session, horizon_days=5) > 0
    occurrence = db_session.query(RideOccurrence).filter_by(
        recurring_booking_id=created.json()["id"]
    ).order_by(RideOccurrence.scheduled_at).first()
    assert occurrence is not None
    assert client.post(
        f"/api/v1/ride-occurrences/{occurrence.id}/skip",
        json={"reason": "Child direct action"},
        headers=child_headers,
    ).status_code == 403


def test_recurring_daily_weekly_occurrences_are_idempotent_and_pauseable(client, db_session):
    headers, profile = create_passenger(client, "recurring@example.com", "+14155550123")
    start = date.today() + timedelta(days=1)
    common = {
        "starts_on": start.isoformat(),
        "ends_on": (start + timedelta(days=14)).isoformat(),
        "local_time": "10:30:00",
        "timezone_name": "Asia/Kolkata",
        "pickup_label": "Home",
        "pickup": {"latitude": 19.07, "longitude": 72.87},
        "dropoff_label": "Office",
        "dropoff": {"latitude": 19.08, "longitude": 72.88},
    }
    daily = client.post(
        "/api/v1/recurring-bookings", json=common | {"frequency": "daily"}, headers=headers
    )
    assert daily.status_code == 201, daily.text
    weekly = client.post(
        "/api/v1/recurring-bookings",
        json=common | {"frequency": "weekly", "weekdays": [start.weekday()]},
        headers=headers,
    )
    assert weekly.status_code == 201, weekly.text
    assert generate_occurrences(db_session, horizon_days=10) >= 2
    count = (
        db_session.query(RideOccurrence)
        .join(RecurringBooking)
        .filter(RecurringBooking.passenger_profile_id == profile["id"])
        .count()
    )
    assert count > 0
    assert generate_occurrences(db_session, horizon_days=10) == 0
    rid = daily.json()["id"]
    assert (
        client.post(f"/api/v1/recurring-bookings/{rid}/pause", headers=headers).status_code == 200
    )
    assert (
        client.post(f"/api/v1/recurring-bookings/{rid}/resume", headers=headers).status_code == 200
    )
    assert occurrence_datetime(date(2027, 3, 14), time(2, 30), ZoneInfo("America/New_York")) is None


def test_occurrence_skip_cancel_and_booking_history_preserve_records(client, db_session):
    headers, _ = create_passenger(client, "cancel-booking@example.com", "+14155550124")
    booking = client.post("/api/v1/bookings", json=booking_payload(), headers=headers).json()
    cancelled = client.post(
        f"/api/v1/bookings/{booking['id']}/cancel",
        json={"reason": "Plans changed"},
        headers=headers,
    )
    assert (
        cancelled.status_code == 200 and cancelled.json()["cancellation_reason"] == "Plans changed"
    )
    assert len(client.get("/api/v1/bookings/history", headers=headers).json()) == 1

    start = date.today() + timedelta(days=2)
    recurrent = client.post(
        "/api/v1/recurring-bookings",
        json={
            "frequency": "daily",
            "starts_on": start.isoformat(),
            "local_time": "11:00:00",
            "timezone_name": "UTC",
            "pickup_label": "Home",
            "pickup": {"latitude": 10, "longitude": 20},
            "dropoff_label": "Clinic",
            "dropoff": {"latitude": 11, "longitude": 21},
        },
        headers=headers,
    ).json()
    assert recurrent
    generate_occurrences(db_session, horizon_days=5)
    occurrence = client.get(
        f"/api/v1/recurring-bookings/{recurrent['id']}/occurrences", headers=headers
    ).json()[0]
    skipped = client.post(
        f"/api/v1/ride-occurrences/{occurrence['id']}/skip",
        json={"reason": "Unavailable"},
        headers=headers,
    )
    assert skipped.status_code == 200 and skipped.json()["status"] == "cancelled"
    stored = db_session.get(RideOccurrence, occurrence["id"])
    assert stored is not None and stored.cancellation_reason == "Skipped: Unavailable"


def test_recurring_schedule_cancellation_preserves_occurrence_history(client, db_session):
    headers, _ = create_passenger(client, "cancel-recurring@example.com", "+14155550125")
    created = create_recurring_schedule(client, headers)
    assert created.status_code == 201, created.text
    recurring = created.json()

    assert generate_occurrences(db_session, horizon_days=5) > 0
    before = client.get(
        f"/api/v1/recurring-bookings/{recurring['id']}/occurrences", headers=headers
    )
    assert before.status_code == 200 and before.json()
    occurrence_ids = {item["id"] for item in before.json()}

    cancelled = client.post(
        f"/api/v1/recurring-bookings/{recurring['id']}/cancel",
        json={"reason": "Plans changed"},
        headers=headers,
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["id"] == recurring["id"]
    assert cancelled.json()["status"] == "cancelled"

    after = client.get(
        f"/api/v1/recurring-bookings/{recurring['id']}/occurrences", headers=headers
    )
    assert after.status_code == 200
    assert {item["id"] for item in after.json()} == occurrence_ids
    assert all(item["status"] == "cancelled" for item in after.json())
    assert all(item["cancellation_reason"] == "Plans changed" for item in after.json())


def test_recurring_schedule_cancellation_is_owner_scoped_and_not_repeatable(client):
    owner_headers, _ = create_passenger(
        client, "cancel-recurring-owner@example.com", "+14155550126"
    )
    other_headers, _ = create_passenger(
        client, "cancel-recurring-other@example.com", "+14155550127"
    )
    created = create_recurring_schedule(client, owner_headers)
    assert created.status_code == 201, created.text
    cancel_url = f"/api/v1/recurring-bookings/{created.json()['id']}/cancel"

    unauthorized = client.post(
        cancel_url, json={"reason": "Not my schedule"}, headers=other_headers
    )
    assert unauthorized.status_code == 404

    cancelled = client.post(
        cancel_url, json={"reason": "Plans changed"}, headers=owner_headers
    )
    assert cancelled.status_code == 200, cancelled.text
    repeated = client.post(
        cancel_url, json={"reason": "Another attempt"}, headers=owner_headers
    )
    assert repeated.status_code == 409
