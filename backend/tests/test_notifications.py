import smtplib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.db.models import Notification, NotificationOutbox
from app.services import notifications as notification_service
from app.services.notifications import enqueue_notification, process_outbox_row


def _auth(client, email: str, phone: str):
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Notification Passenger", "email": email, "phone_number": phone,
        "password": "MobilitySecure!2026",
    })
    assert response.status_code == 201, response.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "MobilitySecure!2026"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, response.json()["id"]


def test_outbox_is_idempotent_and_api_is_recipient_scoped(client, db_session):
    headers, user_id = _auth(client, "notify-one@example.com", "+14155550171")
    other_headers, _ = _auth(client, "notify-two@example.com", "+14155550172")
    enqueue_notification(db_session, user_id=user_id, category="booking", event_type="booking.created",
        event_key="test:booking:created", title="Ride request received", message="Your ride request was received.",
        related_entity_type="booking")
    enqueue_notification(db_session, user_id=user_id, category="booking", event_type="booking.created",
        event_key="test:booking:created", title="Ride request received", message="Your ride request was received.",
        related_entity_type="booking")
    db_session.commit()
    rows = list(db_session.scalars(select(NotificationOutbox).where(NotificationOutbox.event_key == "test:booking:created")))
    assert len(rows) == 1
    assert process_outbox_row(db_session, rows[0].id)
    assert not process_outbox_row(db_session, rows[0].id)

    listed = client.get("/api/v1/notifications", headers=headers)
    assert listed.status_code == 200 and listed.json()["total"] == 1
    notification_id = listed.json()["items"][0]["id"]
    assert client.get("/api/v1/notifications", headers=other_headers).json()["total"] == 0
    assert client.get("/api/v1/notifications/unread-count", headers=headers).json() == {"unread_count": 1}
    marked = client.patch(f"/api/v1/notifications/{notification_id}/read", headers=headers)
    assert marked.status_code == 200 and marked.json()["read_at"]
    assert client.patch(f"/api/v1/notifications/{notification_id}/read", headers=other_headers).status_code == 404
    assert client.get("/api/v1/notifications/unread-count", headers=headers).json() == {"unread_count": 0}
    assert client.get("/api/v1/notifications?limit=0", headers=headers).status_code == 422
    assert client.get("/api/v1/notifications").status_code == 401
    assert not {"provider_outcome", "last_error", "user_id"}.intersection(listed.json()["items"][0])


def test_uncommitted_notification_intent_rolls_back_with_business_transaction(client, db_session):
    _, user_id = _auth(client, "notify-rollback@example.com", "+14155550179")
    event_key = f"test:rollback:{uuid4()}"
    nested = db_session.begin_nested()
    enqueue_notification(db_session, user_id=user_id, category="booking", event_type="booking.created",
        event_key=event_key, title="Ride request received", message="This transaction will roll back.")
    db_session.flush()
    assert db_session.scalar(select(NotificationOutbox.id).where(NotificationOutbox.event_key == event_key))
    nested.rollback()
    assert db_session.scalar(select(NotificationOutbox.id).where(NotificationOutbox.event_key == event_key)) is None


def test_expired_processing_lease_is_recovered_without_duplicate_history(client, db_session):
    _, user_id = _auth(client, "notify-recovery@example.com", "+14155550180")
    event_key = f"test:lease-recovery:{uuid4()}"
    enqueue_notification(db_session, user_id=user_id, category="booking", event_type="booking.created",
        event_key=event_key, title="Ride request received", message="Recover this leased event.")
    db_session.commit()
    row = db_session.scalar(select(NotificationOutbox).where(NotificationOutbox.event_key == event_key))
    row.status = "processing"
    row.attempt_count = 1
    row.locked_until = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    assert process_outbox_row(db_session, row.id)
    assert not process_outbox_row(db_session, row.id)
    assert db_session.scalar(select(NotificationOutbox.status).where(NotificationOutbox.id == row.id)) == "processed"
    assert len(list(db_session.scalars(select(Notification).where(Notification.event_key == event_key)))) == 1


def test_mark_all_read_updates_only_authenticated_recipient(client, db_session):
    headers, user_id = _auth(client, "notify-all@example.com", "+14155550175")
    for index in range(2):
        enqueue_notification(db_session, user_id=user_id, category="booking", event_type="booking.created",
            event_key=f"test:read-all:{index}", title="Ride request received", message="Received.")
    db_session.commit()
    rows = list(db_session.scalars(select(NotificationOutbox).where(NotificationOutbox.user_id == user_id)))
    for row in rows:
        process_outbox_row(db_session, row.id)
    result = client.patch("/api/v1/notifications/read-all", headers=headers)
    assert result.status_code == 200 and result.json()["unread_count"] == 0
    assert db_session.scalar(select(Notification.read_at).where(Notification.user_id == user_id).limit(1)) is not None


def test_preferences_default_and_update_are_persisted(client):
    headers, _ = _auth(client, "notify-pref@example.com", "+14155550173")
    initial = client.get("/api/v1/notifications/preferences", headers=headers)
    assert initial.status_code == 200 and initial.json()["in_app_enabled"] is True
    saved = client.patch("/api/v1/notifications/preferences", headers=headers, json={"email_enabled": True, "reminders": False})
    assert saved.status_code == 200
    assert saved.json()["email_enabled"] is True and saved.json()["reminders"] is False


def test_booking_creation_writes_notification_intent_in_same_transaction(client, db_session):
    headers, user_id = _auth(client, "notify-booking@example.com", "+14155550174")
    from datetime import UTC, datetime, timedelta

    response = client.post("/api/v1/bookings", headers=headers, json={
        "scheduled_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "pickup_label": "Library", "pickup": {"latitude": 40.7, "longitude": -73.9},
        "dropoff_label": "Clinic", "dropoff": {"latitude": 40.8, "longitude": -73.8},
        "passenger_count": 1,
    })
    assert response.status_code == 201, response.text
    event = db_session.scalar(select(NotificationOutbox).where(NotificationOutbox.user_id == user_id))
    assert event is not None and event.event_type == "booking.created"


def test_email_failure_retries_but_keeps_primary_in_app_notification(client, db_session, monkeypatch):
    headers, user_id = _auth(client, "notify-retry@example.com", "+14155550176")
    client.patch("/api/v1/notifications/preferences", headers=headers, json={"email_enabled": True})
    enqueue_notification(db_session, user_id=user_id, category="billing", event_type="payment.failed",
        event_key="test:email-retry", title="Payment needs attention", message="Review your billing.")
    db_session.commit()
    row = db_session.scalar(select(NotificationOutbox).where(NotificationOutbox.event_key == "test:email-retry"))

    def fail_email(*_args):
        raise smtplib.SMTPException("provider unavailable")

    monkeypatch.setattr(notification_service, "_send_email", fail_email)
    assert not process_outbox_row(db_session, row.id)
    db_session.refresh(row)
    assert row.status == "pending" and row.attempt_count == 1 and row.next_attempt_at > datetime.now(UTC)
    assert db_session.scalar(select(Notification.id).where(Notification.event_key == row.event_key)) is not None


def test_retries_become_terminal_after_six_attempts(client, db_session, monkeypatch):
    headers, user_id = _auth(client, "notify-dead@example.com", "+14155550177")
    client.patch("/api/v1/notifications/preferences", headers=headers, json={"email_enabled": True})
    enqueue_notification(db_session, user_id=user_id, category="billing", event_type="payment.failed",
        event_key="test:terminal-delivery", title="Payment needs attention", message="Review your billing.")
    db_session.commit()
    row = db_session.scalar(select(NotificationOutbox).where(NotificationOutbox.event_key == "test:terminal-delivery"))
    row.attempt_count = 5
    db_session.commit()
    monkeypatch.setattr(notification_service, "_send_email", lambda *_: (_ for _ in ()).throw(smtplib.SMTPException()))
    assert not process_outbox_row(db_session, row.id)
    db_session.refresh(row)
    assert row.status == "dead" and row.attempt_count == 6


def test_development_email_is_explicitly_simulated(client, db_session, monkeypatch, caplog):
    headers, user_id = _auth(client, "notify-email@example.com", "+14155550178")
    client.patch("/api/v1/notifications/preferences", headers=headers, json={"email_enabled": True})
    enqueue_notification(db_session, user_id=user_id, category="booking", event_type="booking.created",
        event_key="test:simulated-email", title="Ride request received", message="Your ride request was received.")
    db_session.commit()
    row = db_session.scalar(select(NotificationOutbox).where(NotificationOutbox.event_key == "test:simulated-email"))
    assert process_outbox_row(db_session, row.id)
    db_session.refresh(row)
    assert row.provider_outcome["email"]["outcome"] == "simulated"
    assert "simulated_email" in caplog.text and "notify-email@example.com" not in caplog.text
