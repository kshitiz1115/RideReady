# Driver matching and assignment engine

## Architecture

Candidate discovery and matching live in `backend/app/services/matching.py`; HTTP routes adapt the service in `backend/app/api/v1/routes/assignments.py`. The implementation reuses booking, recurring occurrence, driver, vehicle, driver schedule, verification, user role, and vehicle capability records. It adds a reviewed driver-assistance capability link and a history-preserving `ride_assignments` table. A recurring schedule is never assigned: each `RideOccurrence` is matched independently.

```mermaid
flowchart TD
    A[Pending booking or scheduled occurrence] --> B[Read pickup and ride requirements]
    B --> C[PostGIS radius discovery]
    C --> D{Driver, vehicle, schedule and capability hard filters}
    D -->|No eligible pair| E[Leave ride unassigned]
    D -->|Eligible pairs| F[Rank by normalized straight-line distance]
    F --> G[Admin offer or periodic best-candidate offer]
    G --> H[Persist OFFERED reservation]
    H --> I{Driver response before expiry?}
    I -->|Accept and recheck passes| J[Lock ride row, persist ACCEPTED, update ride assignment]
    I -->|Reject, expire, cancel or eligibility changed| K[Persist terminal history]
    K --> L[Periodic task retries next untried candidate]
```

## Mandatory eligibility

All checks run before scoring. A score can never make an ineligible pair eligible.

- Driver account must be active, carry the server-provisioned `DRIVER` role, have `verification_status=verified`, `background_status=cleared`, an unexpired licence, and `is_available=true`.
- If weekly availability rows exist, the complete configured ride interval must fit one local availability window in the driver's IANA time zone. Empty schedule rows mean the driver's explicit availability flag is unrestricted by weekly hours. Cross-midnight windows are not represented by the current schedule schema and therefore do not match.
- Driver location must be present and updated within `MATCHING_LOCATION_MAX_AGE_MINUTES` (default 120). The point must fall inside `MATCHING_PICKUP_RADIUS_METERS` (default 25,000).
- Vehicle must be active and admin-verified, have enough seats, and not have expired insurance when an expiry date is recorded.
- A wheelchair requirement needs the explicit wheelchair-accessible flag and at least one wheelchair space. Ramp, lift, securement, step-free, assisted entry, extra luggage, oxygen storage, and other supported capability flags are checked against explicit capability links; no vehicle capability is inferred from make/model/category.
- Assistance needs such as transfer, visual/hearing assistance, service animal, assisted entry, and `other` require both the corresponding vehicle capability and an administrator-reviewed driver capability. Driver capabilities are updated at `PUT /api/v1/admin/drivers/{driver_profile_id}/assistance-capabilities`; drivers cannot self-assert them.
- Existing active offers and accepted assignments are checked for overlapping reservation intervals for both driver and vehicle. An unsupported mandatory accessibility need yields no candidates, not a weaker match.

Passenger profile requirements and ride-specific requirements are combined. The engine currently understands the need values backed by the explicit capability catalog. A need with no corresponding safe capability mapping is treated as unsupported and excludes all candidates.

## Ranking

The current ranking signal is pickup-to-driver straight-line geography from PostGIS `ST_Distance` on geography points. The distance score is normalized to `[0, 1]` by the configured search radius, multiplied by `MATCHING_DISTANCE_WEIGHT` (itself constrained to `[0, 1]`), and ties are deterministic. Candidate and assignment responses retain a breakdown for admin inspection. This is **not** road distance or travel time. No ETA, reliability, non-accessibility passenger preference, or utilization value is fabricated; those signals are not currently available in the data model. No batch optimizer is installed: ordinary filtering/ranking is appropriate for the implemented single-ride flow. Add CP-SAT only with a real batch-assignment use case and an objective validated against these same hard constraints.

## Assignment lifecycle and concurrency

`OFFERED` reserves its driver and vehicle until a response, cancellation, or expiration. The driver must accept; an offer calculation alone does not assign a ride. Acceptance rechecks live eligibility, locks the assignment and ride rows, records acceptance, and updates the existing booking/occurrence assignment references. Admin direct assignment performs the same hard checks and confirms immediately. Reassignment changes the prior accepted record to `REASSIGNMENT_REQUIRED` and creates a new offer; if no replacement is eligible, the transaction rolls back and the existing assignment remains intact. Rejection reasons, cancellation reasons, score breakdown, actors, timestamps, and terminal states remain in assignment history.

The migration enables PostgreSQL `btree_gist` and adds GiST exclusion constraints over `tstzrange(starts_at, ends_at, '[)')` for active driver and vehicle reservations. Partial unique indexes permit at most one accepted assignment per booking or occurrence. Ride-row locks serialize offers and acceptance for one ride; exclusion constraints serialize competing assignments across different rides. Duplicate offers that conflict are rejected rather than duplicated. Booking cancellation, recurring-schedule cancellation/edit, and occurrence cancellation release active assignment rows without deleting history.

The booking/occurrence schema does not currently store expected ride duration. Reservation end time therefore uses `MATCHING_DEFAULT_RIDE_DURATION_MINUTES` (default 90); tune this to operational policy before production dispatch. Offers expire after `MATCHING_OFFER_EXPIRY_MINUTES` (default 5). `MATCHING_GENERATION_INTERVAL_SECONDS` controls the retry/expiry Celery Beat cadence (default 60).

## API

Admin-only:

- `GET /api/v1/admin/bookings/{booking_id}/candidates`
- `GET /api/v1/admin/ride-occurrences/{occurrence_id}/candidates`
- `POST /api/v1/admin/bookings/{booking_id}/offers`
- `POST /api/v1/admin/ride-occurrences/{occurrence_id}/offers`
- `POST /api/v1/admin/bookings/{booking_id}/assign` (eligible, immediate admin confirmation)
- `POST /api/v1/admin/ride-occurrences/{occurrence_id}/assign`
- `POST /api/v1/admin/assignments/{assignment_id}/reassign`
- `GET /api/v1/admin/assignments` (latest 500 history rows)
- `PUT /api/v1/admin/drivers/{driver_profile_id}/assistance-capabilities`

Driver-only:

- `GET /api/v1/drivers/me/assignment-offers`
- `GET /api/v1/drivers/me/assignments` (accepted current/future assignment records)
- `POST /api/v1/drivers/me/assignments/{assignment_id}/accept`
- `POST /api/v1/drivers/me/assignments/{assignment_id}/reject`
- `PATCH /api/v1/drivers/me/location` (validated coordinate, updates freshness timestamp)
- `PUT /api/v1/drivers/me/availability/schedule?timezone_name=...` (existing route accepts a time zone)

Passenger-only, ownership-scoped and intentionally safe (no driver personal or verification data):

- `GET /api/v1/bookings/{booking_id}/assignment`
- `GET /api/v1/ride-occurrences/{occurrence_id}/assignment`

## Background processing

Celery task `app.tasks.matching.process_pending_rides` expires unanswered offers and walks future requested bookings and active recurring occurrences, creating at most one open offer per ride and skipping previously attempted drivers. The task is safe to rerun; DB constraints remain the final concurrency guard. It runs in the existing Celery app and broker:

```powershell
cd backend
.venv\Scripts\celery.exe -A app.tasks.celery_app:celery_app worker --loglevel=INFO --pool=solo
.venv\Scripts\celery.exe -A app.tasks.celery_app:celery_app beat --loglevel=INFO
```

On Windows, Celery's `solo` pool is used for local development. Use a supported production worker pool on the deployment platform.

## Migrations and configuration

```powershell
cd backend
.venv\Scripts\alembic.exe upgrade head
```

Configure `MATCHING_PICKUP_RADIUS_METERS`, `MATCHING_DEFAULT_RIDE_DURATION_MINUTES`, `MATCHING_OFFER_EXPIRY_MINUTES`, `MATCHING_GENERATION_INTERVAL_SECONDS`, `MATCHING_DISTANCE_WEIGHT`, and `MATCHING_LOCATION_MAX_AGE_MINUTES` in `.env`; safe development examples are in the repository `.env.example`. Driver location must be supplied by an authenticated driver client or operations process. There is no background GPS provider, geocoder, routing provider, service-area model, or external government verification integration in this milestone.

## Known limitations

- Location is self-reported by the driver endpoint and freshness-limited; GPS spoofing detection is outside scope.
- The existing schema has no driver service-area or vehicle-specific calendar/maintenance model, so no such restrictions can be applied yet.
- Candidate scores use straight-line distance only. There are no road ETA, reliability, preference, utilization, dispatch, or batch optimization integrations.
- The duration reservation is configurable but an estimate until ride-duration data is added to booking policy.
- The current API provides operational matching/assignment data, not driver/passenger assignment screens.
