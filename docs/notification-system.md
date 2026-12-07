# Notification system

## Architecture

Notifications use PostgreSQL as the source of truth. Feature services add a `NotificationOutbox` row in the same SQLAlchemy transaction as the booking, assignment, or billing change. Celery later materializes an in-app `Notification` and attempts any explicitly opted-in email delivery. The unique event key makes outbox insertion and in-app materialization idempotent. Delivery is at-least-once for external SMTP: a process crash after a remote server accepts mail but before the database commit can result in a repeated email. SMTP itself has no provider idempotency contract in this implementation.

`NotificationPreference` is per-user. In-app is enabled by default and email is opt-in. Safety category notifications force in-app persistence regardless of the ordinary preference flags. No emergency incident endpoint or trusted-contact dispatch workflow exists in this codebase; notifications do not contact trusted contacts, emergency services, phone or SMS channels.

## Database and migration

The additive migration `c42e9a7d31bf_add_notification_outbox.py` adds:

- `notifications`: recipient-scoped history, read timestamp, related entity pointer and non-sensitive delivery metadata.
- `notification_preferences`: in-app/email and booking, assignment, billing, reminder switches.
- `notification_outbox`: stable event key, retry count/time, processing lease, terminal state, last error and provider outcome.

Apply with `cd backend; .venv\\Scripts\\python.exe -m alembic upgrade head`. Check migration state with `... -m alembic current` and schema drift with `... -m alembic check`. No existing rows or tables are dropped.

## Events currently emitted

| Source | Event |
| --- | --- |
| Booking service | `booking.created`, `booking.cancelled` |
| Recurring booking routes | `recurring_booking.paused`, `.resumed`, `.cancelled` |
| Matching service | `assignment.offer_created` to the offered driver; `assignment.assigned` to the passenger after initial offer acceptance or administrative confirmation; `assignment.reassigned` after a replacement driver accepts; offer rejection and expiry to administrators |
| Billing audit service | Subscription created/paused/resumed/cancelled/activated, payment succeeded/failed, renewal succeeded/failed, grace period started, refund processed |
| Periodic reminder worker | `ride.upcoming_reminder` for existing one-time bookings and generated recurring occurrences; `subscription.renewal_approaching` when a stored renewal time is within the configured window |

All event writes are in the source transaction. Reminders use stable entity IDs and renewal timestamps to avoid duplicate rows across periodic scans. There is no ride-completion lifecycle or trusted-contact notification workflow.

## API

All routes require a valid bearer access token and scope records to the authenticated user:

- `GET /api/v1/notifications?limit=30&offset=0&unread_only=false`
- `GET /api/v1/notifications/unread-count`
- `PATCH /api/v1/notifications/{notification_id}/read`
- `PATCH /api/v1/notifications/read-all`
- `GET /api/v1/notifications/preferences`
- `PATCH /api/v1/notifications/preferences`

Notifications intentionally omit outbox state, provider diagnostics, sensitive accessibility profile contents and private user records. Unknown or other-user notification IDs return 404.

## Delivery channels and configuration

- In-app delivery is persisted by the worker after it consumes the outbox row.
- Development email is a simulation. Logs include a masked recipient and event type only; they do not claim delivery.
- Production email uses configured SMTP with STARTTLS. `ENVIRONMENT=production` requires `SMTP_HOST` and `EMAIL_FROM_ADDRESS`; set `SMTP_PORT`, and optionally `SMTP_USERNAME` / `SMTP_PASSWORD` for the provider account. Credentials belong in deployment secrets, never `.env.example` or source control.
- Browser/mobile push is not implemented and no push provider is configured.
- No SMS, phone-call or emergency-service delivery is implemented.

## Background processing

Run the existing Celery application and Beat scheduler from `backend`:

```powershell
.venv\\Scripts\\celery.exe -A app.tasks.celery_app.celery_app worker --pool=solo --loglevel=INFO
.venv\\Scripts\\celery.exe -A app.tasks.celery_app.celery_app beat --loglevel=INFO
```

Beat schedules `app.tasks.notifications.process_outbox` and `app.tasks.notifications.enqueue_ride_reminders`. The outbox uses a short row lock, bounded six attempts and capped exponential retry delay, then marks terminal errors `dead`; retry logs expose exception class, not provider credentials or message content. Ride reminders scan a configurable upcoming window (`NOTIFICATION_REMINDER_WINDOW_MINUTES`).

Settings: `NOTIFICATION_OUTBOX_INTERVAL_SECONDS`, `NOTIFICATION_REMINDER_INTERVAL_SECONDS`, `NOTIFICATION_REMINDER_WINDOW_MINUTES`, and the SMTP variables above. Email preferences only request an attempt; they are not evidence that an email was delivered.

## Frontend

The authenticated app layout provides a notification bell, unread count polling once per minute, a recent-notifications popover, `/notifications` history, and `/notifications/preferences`. List and count queries invalidate after read actions. Related links are limited to currently supported booking, assignment, recurring-booking and subscription routes. This is polling, not WebSocket, push, or live location tracking.

## Manual verification

1. Apply the migration and run API, Celery worker and Beat against the configured PostgreSQL and Redis. For local cookie-based auth, open the frontend at `http://localhost:5173` to match the example API origin `http://localhost:8000`; mixing `localhost` and `127.0.0.1` can prevent `SameSite=Lax` refresh cookies from being sent.
2. Sign in as a passenger, create or cancel a future booking, then confirm an outbox row appears before the worker consumes it and an in-app notification appears afterward.
3. Mark a notification read and verify the unread badge updates; sign in as a second user and confirm the first user’s notification ID is not accessible.
4. Set email preference true in development and inspect the worker log for a masked `simulated_email` line. Do not interpret that as a sent email.
5. Exercise assignment acceptance and billing transitions; confirm only the affected driver/passenger/subscription owner receives the event.

## Limitations

- A production SMTP provider must be configured and exercised separately. Delivery is at-least-once across the external SMTP/database boundary.
- No event transport over WebSockets, push notifications, SMS, trusted-contact alerts, emergency services, or ride start/completion exists.
- The current email transport is synchronous inside an outbox task and relies on bounded task scheduling/retry; a dedicated provider adapter can replace it later.

## Milestone 8B verification (2026-12-07)

### Environment and migration

- The Docker CLI could not contact the Docker Desktop Linux engine. The configured Windows-host PostgreSQL (`localhost:5433`) and Redis (`localhost:6380`) were nevertheless reachable directly; Redis `PING` succeeded.
- `alembic current` and `alembic heads` both reported `c42e9a7d31bf`; the notification migration was already applied. `alembic check` reported `No new upgrade operations detected.` No migration was needed or applied during this verification.
- `celery inspect registered` found one online worker with the notification outbox and reminder task names registered. There is one `celery_app` and the existing Beat schedule includes outbox processing and reminder enqueueing. Email sending is handled inside `process_outbox`; it is not a separate Celery task.

### Reliability and API checks

- `enqueue_notification` remains commit-free; booking creation persists the booking and outbox intent together. A PostgreSQL-backed rollback test confirms uncommitted intents disappear.
- Unique event keys and PostgreSQL `ON CONFLICT DO NOTHING` prevent duplicate outbox and in-app records. Tests cover repeated insertion and repeated processing.
- PostgreSQL-backed tests cover an expired processing lease being recovered, bounded retries, and terminal `dead` state after six failed attempts. A two-session concurrent processing probe confirmed one worker held the persisted lease while the second skipped the same row; only one notification was stored.
- Authenticated recipient scoping, cross-user 404 on read, unauthenticated 401, invalid pagination 422, unread counts, mark-read, preference persistence and safe response fields are covered by PostgreSQL-backed API tests.
- A real local browser workflow used the Vite UI, live FastAPI, PostgreSQL and the Celery worker: passenger registration, booking creation, outbox task execution, notification history display, mark-read/unread count, preference update and reload persistence, booking cancellation, cancellation notification delivery, and mark-all-read all succeeded. The disposable browser account, its booking and notification records were explicitly removed afterward.
- A separate real API/Celery task check processed booking-created and booking-cancelled intents; reprocessing did not create a duplicate. Assignment acceptance/rejection and billing activation event intents are verified in PostgreSQL-backed feature tests. The full worker-to-UI delivery path was exercised live for booking lifecycle events, not for assignment or billing.
- Reassignment tracing found that replacement-driver acceptance emitted the generic `assignment.assigned` event. It now emits `assignment.reassigned` only after the replacement driver accepts (not when an unaccepted replacement offer is created); the PostgreSQL-backed matching test asserts this transaction-scoped outbox event.

### Test results and findings

- Initial backend run: 10 failures. Two were caused by a real `enqueue_for_roles` bug that supplied `event_key` twice and broke driver rejection/expiry actions. The other eight were test-data issues against the retained development database: seven notification tests used `.test` email addresses rejected by the actual registration validator, and a driver test collided with an already-used fixed phone number.
- Fixed the role-recipient event-key construction. Updated test identities to valid email domains and unique validator-compatible phone numbers; no database records were deleted to make tests pass.
- Final backend run: `70 passed, 1 warning` (Starlette/httpx deprecation).
- Backend Ruff and `compileall` passed. Frontend Vitest previously passed `76/76` across 8 files; a later exact `npm test` full-suite rerun had one timing failure in the assignment-list test (query still loading at assertion). The same test passed in isolation immediately afterward; the failure appears load-sensitive and remains a reliability limitation, not suppressed. Production build passed with a Vite chunk-size advisory; Playwright: `7 passed`. `git diff --check` passed (Git may emit CRLF conversion notices).
- The local browser revealed that Playwright's prior `127.0.0.1` base URL differed from the documented `localhost` API origin. The default Playwright URL now uses `localhost`, matching the `SameSite=Lax` refresh-cookie setup. Direct browser verification confirmed session refresh and preference persistence when origins matched.

### Fixture-only versus live checks

- Unit and Playwright suites use mocked/fixture responses for their UI assertions; they are not represented as backend E2E tests.
- Live backend/browser verification above used the real configured database and an online Celery worker. The development email provider is a logger simulator and no real email was sent. `process_outbox` returned processed counts from the brokered task; a distinct email task does not exist.
- Docker Desktop itself remained unavailable through `docker ps`, despite local database, Redis and Celery connectivity. No volumes or user data were deleted.
