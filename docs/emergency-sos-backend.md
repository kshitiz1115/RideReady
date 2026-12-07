# Emergency & SOS backend

## Existing foundation and migration

MobilityMate already had `trusted_contacts` and `emergency_incidents`, a PostGIS geography point, and an emergency status enum. Trusted contacts include the `notify_on_emergency` consent switch. The existing notification outbox supports in-app safety notifications. There was no SOS API, incident status audit table, incident idempotency key/reference, or assigned-driver link.

Migration `2bd73a1c90ef` follows `c42e9a7d31bf`. It renames the persisted `open` enum value to `active` (the Python `OPEN` alias remains for compatibility), adds incident references, passenger-scoped idempotency keys and an optional driver foreign key, and creates the append-only status-event table. Existing incident rows are retained and backfilled with stable references/keys and an available assigned driver. Existing incidents have no fabricated transition history.

Apply and verify:

```powershell
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m alembic current
.venv\Scripts\python.exe -m alembic check
```

## API

All endpoints require an active authenticated account.

| Method and path | Permission | Behavior |
| --- | --- | --- |
| `POST /api/v1/emergency/incidents` | Passenger | Activates SOS for the passenger's own active booking or occurrence. Requires `Idempotency-Key` (8–128 characters). |
| `GET /api/v1/emergency/incidents/{incident_id}` | Owning passenger, assigned driver, or admin | Returns authorized incident details and status history. Other users receive 404. |
| `GET /api/v1/drivers/me/emergency-incidents?limit=30&offset=0` | Driver | Lists only incidents attached to rides assigned to that driver. |
| `POST /api/v1/drivers/me/emergency-incidents/{incident_id}/acknowledge` | Assigned driver | Moves an active incident to acknowledged. |
| `GET /api/v1/admin/emergency/incidents` | Admin | Filter by `status`, timezone-aware `occurred_after`/`occurred_before`, `reference`; paginated with `limit` and `offset`. |
| `GET /api/v1/admin/emergency/incidents/{incident_id}` | Admin | Returns incident and actor-attributed status history. |
| `PATCH /api/v1/admin/emergency/incidents/{incident_id}/status` | Admin | Applies a valid status transition; body is `{ "status": "acknowledged|resolved|false_alarm", "reason": "..." }`. |

Activation body:

```json
{
  "ride_type": "booking",
  "ride_id": "<UUID>",
  "incident_type": "medical assistance",
  "description": "Optional short description",
  "latitude": 37.71,
  "longitude": -122.41
}
```

Coordinates are optional but must be supplied together and in range. They are caller-provided coordinates only; no live GPS is inferred. Occurrence IDs identify one generated ride, never the recurring parent. A booking must be confirmed and have an accepted assignment whose time window includes activation. An occurrence must be driver-en-route or picked-up and have an active accepted assignment.

The API returns a stable incident UUID, generated `SOS-...` reference, assigned driver profile ID when available, coordinates when supplied, status and history. It does not return trusted-contact details, driver private information, or credentials.

## Lifecycle and notifications

New incidents start `active`. Allowed transitions are `active → acknowledged|resolved|false_alarm` and `acknowledged → resolved|false_alarm`. Assigned drivers may acknowledge only their rides; only administrators may resolve or mark false alarms. Every transition records previous/new status, actor, time and reason. Terminal states cannot transition further.

The incident, activation history and notification outbox intents are committed in the same transaction. Replaying the same passenger/idempotency key and ride returns the existing incident; reusing a key for another ride returns 409. Outbox event keys deduplicate delivery per incident and recipient.

Activation sends minimal in-app safety notifications to administrators, the assigned driver, and eligible trusted contacts. A contact must have `notify_on_emergency=true`, match an active user account's verified phone, and, if an email is stored, match that account's verified email as well. Messages contain only the incident reference. Contacts without a verified matching account are not sent anything; no phone/SMS or external email dispatch is configured. Safety notifications remain in-app even if the user's ordinary in-app preference is disabled.

## Limitations

- This records and routes an in-app incident only. It does not contact police, ambulance, emergency services, SMS or a real email provider and is not a substitute for contacting local emergency services.
- No live location feed exists; coordinates are optional activation input.
- Trusted-contact database records pre-exist, but there is no trusted-contact management API in this backend milestone.
- Historical incidents receive stable references and idempotency keys but no invented status events.

## Verification

- PostgreSQL and Redis were reachable from the backend environment.
- Focused SOS and existing trusted-contact model tests: `6 passed` against PostgreSQL/PostGIS. Coverage includes idempotency, verified contact consent, assigned-driver access/acknowledgement, admin filtering/resolution, invalid transitions, rollback, and duplicate outbox processing.
- Full backend suite: `75 passed, 1 warning` (the existing Starlette/httpx deprecation).
- Ruff and `compileall` passed. Alembic current/head is `2bd73a1c90ef`; `alembic check` reports no schema drift. `git diff --check` passed.
- The outbox processor function was exercised in the PostgreSQL-backed SOS test; no external SMS/email or separate live Celery broker delivery was claimed by this milestone verification.
