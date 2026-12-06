# Booking engine

## Scope and lifecycle

Bookings are created by authenticated users with the passenger role, and the passenger profile is resolved from the JWT-authenticated account. The API never accepts a passenger ID. New one-time bookings use `requested` status and have no driver or vehicle assignment; dispatch/matching is intentionally out of scope. Records are cancelled rather than deleted, and cancellation reasons and timestamps are retained.

```mermaid
stateDiagram-v2
    [*] --> requested: passenger creates booking
    requested --> confirmed: later workflow
    requested --> cancelled: passenger/admin cancellation
    confirmed --> cancelled: passenger/admin cancellation
    confirmed --> completed: later ride workflow
    confirmed --> no_show: later ride workflow
```

## Endpoints

All passenger endpoints require a valid access token, an active account, and the passenger role.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/bookings` | Create a one-time, unassigned booking |
| GET | `/api/v1/bookings` | List the authenticated passenger's bookings |
| GET | `/api/v1/bookings/upcoming` | List nonterminal bookings scheduled from now |
| GET | `/api/v1/bookings/history` | List cancelled/completed/no-show bookings |
| GET | `/api/v1/bookings/{id}` | Retrieve an owned booking, including coordinates |
| POST | `/api/v1/bookings/{id}/cancel` | Cancel an owned booking with a reason |
| POST | `/api/v1/recurring-bookings` | Create a recurring schedule |
| GET | `/api/v1/recurring-bookings` | List owned recurring schedules |
| PATCH | `/api/v1/recurring-bookings/{id}` | Edit a future schedule |
| POST | `/api/v1/recurring-bookings/{id}/pause` | Pause generation; existing instances remain |
| POST | `/api/v1/recurring-bookings/{id}/resume` | Resume generation |
| POST | `/api/v1/recurring-bookings/{id}/cancel` | Cancel schedule and optionally its unassigned future instances |
| GET | `/api/v1/recurring-bookings/{id}/occurrences` | List generated instances |
| POST | `/api/v1/ride-occurrences/{id}/skip` | Cancel one unassigned instance as skipped |
| POST | `/api/v1/ride-occurrences/{id}/cancel` | Cancel one unassigned instance |

Administrator-only endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/admin/bookings/{id}/cancel` | Cancel regardless of passenger deadline |
| POST | `/api/v1/admin/recurring-bookings/generate-occurrences` | Trigger the idempotent generator manually |
| POST | `/api/v1/admin/ride-occurrences/{id}/cancel` | Cancel a scheduled occurrence regardless of passenger cutoff |

## Validation and coordinates

Pickup/drop-off points are stored in the existing PostGIS `geography(POINT, 4326)` fields, with input longitude and latitude range validation. One-time bookings must be at least five minutes in the future and passenger count is constrained to 1–12. Accessibility selections and assistance instructions are stored as a booking-time JSON snapshot; the optional general notes use the existing passenger notes column.

Recurring start/end dates and local departure time are interpreted in an IANA timezone. Weekly weekdays use ISO/Python numbering, Monday `0` through Sunday `6`; the values must be unique. Daily and weekly frequencies repeat every `interval_count` days or seven-day blocks respectively. Monthly schedules repeat on the start date's day-of-month and skip months without that date. Custom recurrence uses one of:

```json
{"unit":"day","interval":2}
{"unit":"week","interval":2,"weekdays":[0,2,4]}
{"unit":"month","interval":1,"day_of_month":31}
```

Custom monthly rules clamp to the month's final day. Invalid timezone names, recurrence shapes, coordinates, passenger counts, and naive one-time datetimes are rejected.

## Occurrence generation and edits

`generate_occurrences` is safe to run repeatedly: PostgreSQL's unique `(recurring_booking_id, scheduled_at)` constraint plus `ON CONFLICT DO NOTHING` prevents duplicates. It generates active schedules from each schedule's local current date up to the configured horizon (inclusive), omitting already-past instants. A nonexistent local wall time during the spring DST jump is skipped; an ambiguous fall-back time uses the earlier offset. Occurrence instants are stored timezone-aware in UTC.

Celery Beat is configured to enqueue generation every `BOOKING_OCCURRENCE_GENERATION_INTERVAL_SECONDS` (default 900 seconds). Run a Celery worker with beat enabled (`celery -A app.tasks.celery_app.celery_app worker -B`) in an environment with the API's database and Redis settings. The admin trigger is available for operations/manual recovery. Pausing stops future generation without changing existing occurrences; resuming is additive. Editing preserves historical and assigned occurrences, leaves any future unassigned instants still matching the revised schedule untouched, and marks superseded future instances cancelled with a reason. The next generator run creates newly scheduled instants. Route/accessibility updates live on the recurring parent and are therefore reflected by consumers reading the current schedule; occurrence rows currently do not snapshot route details.

## Cancellation

One-time cancellation cutoff is configured by `BOOKING_CANCELLATION_CUTOFF_MINUTES` (default 60). Recurring instances use their per-schedule `cancellation_cutoff_minutes`. Passenger cancellation is rejected inside the cutoff; administrators can override a one-time booking deadline. Recurring cancellation follows `cancel_future_occurrences` and changes only future, unassigned `scheduled` rows; all cancelled history remains stored. Individual occurrence skip/cancel likewise requires an unassigned scheduled instance and honors its schedule cutoff.

## Migrations and configuration

Apply schema updates from `backend/` with `alembic upgrade head`. New non-null passenger count/accessibility columns are backfilled with safe defaults. Monthly is added to the existing PostgreSQL enum with an Alembic autocommit block (required by PostgreSQL before the updated check constraint can reference it).

Optional settings in the root `.env`:

- `BOOKING_OCCURRENCE_HORIZON_DAYS=60`
- `BOOKING_CANCELLATION_CUTOFF_MINUTES=60`
- `BOOKING_OCCURRENCE_GENERATION_INTERVAL_SECONDS=900`

No frontend, driver matching, payment, or route-estimation behavior is implemented in this milestone.
