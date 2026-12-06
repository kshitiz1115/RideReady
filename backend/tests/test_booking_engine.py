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
