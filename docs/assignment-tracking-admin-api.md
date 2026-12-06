# Assignment Tracking and Admin Operations API

This milestone extends the existing assignment workflow with passenger-safe trip tracking, driver-authorized assignment details, administrator matching diagnostics and append-only status history. It reuses `RideAssignment`, `Booking`, `RideOccurrence`, driver/vehicle verification and the existing matching eligibility service. Recurring assignments always target an individual `RideOccurrence`, never its recurring parent.

## Authorization and data exposure

All endpoints are under `/api/v1` and require the existing JWT bearer authentication. Passenger routes require `PASSENGER` and verify ownership through the authenticated user's passenger profile. Driver routes require `DRIVER` and filter by the authenticated user's driver profile. Admin routes require `ADMIN`.

Passenger detail contains journey labels/coordinates, passenger count, public driver name and experience, vehicle information, assignment timestamps/status, and public status transitions. It omits driver contact information, passenger identity/contact details, free-text accessibility instructions, verification documents, matching scores and internal review information. Driver detail contains only structured assistance requirements needed to operate the ride and the assigned vehicle. Admin diagnostics expose non-sensitive exclusion reason codes and matching outcomes.

## Passenger endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /passengers/me/assignments?limit=50` | List tracking summaries for the passenger's one-time bookings and generated occurrences (`limit` 1–100). |
| `GET /bookings/{booking_id}/assignment` | Current booking tracking; retained as a compatibility alias. |
| `GET /bookings/{booking_id}/assignments` | Same tracking response using plural resource path. |
| `GET /bookings/{booking_id}/assignments/{assignment_id}` | One authorized assignment in the booking's history. |
| `GET /ride-occurrences/{occurrence_id}/assignment` | Current tracking for a generated recurring occurrence. |
| `GET /ride-occurrences/{occurrence_id}/assignments` | Same tracking response using plural resource path. |
| `GET /ride-occurrences/{occurrence_id}/assignments/{assignment_id}` | One authorized assignment associated with that occurrence. |

Tracking responses include `tracking_status` (`unassigned`, `offered`, `assigned`, `cancelled`, or `no_match`), an explanatory message, current assignment when applicable, and assignment history. A specific booking/occurrence response checks current candidate availability before returning `no_match`; a list summary avoids running a matching scan per row and reports `unassigned` when there is no active assignment. Ownership failures use 404 to avoid confirming another passenger's resource.

## Driver endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /drivers/me/assignment-offers` | Unexpired offers assigned to the authenticated driver. |
| `GET /drivers/me/assignments` | Accepted, upcoming assignments for the authenticated driver. |
| `GET /drivers/me/assignments/{assignment_id}` | Safe operational detail and status history for that driver's assignment. |
| `POST /drivers/me/assignments/{assignment_id}/accept` | Accept an owned offer (approved driver required). |
| `POST /drivers/me/assignments/{assignment_id}/reject` | Reject an owned offer with `{ "reason": "..." }`. |

Driver response fields include the assignment/booking or occurrence reference, schedule and timezone, pickup/drop-off labels and coordinates, passenger count, structured accessibility requirements, assigned vehicle, offer/response timestamps and status history. No trip-start or trip-completion operation is added.

## Admin endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /admin/matching-queue?limit=50` | Future unassigned bookings and active recurring occurrences with eligible-candidate count and outcome. |
| `GET /admin/bookings/{booking_id}/candidates` | Ranked eligible driver/vehicle candidates. |
| `GET /admin/ride-occurrences/{occurrence_id}/candidates` | Ranked eligible candidates for one occurrence. |
| `GET /admin/bookings/{booking_id}/candidate-results` | Candidate eligibility results, including safe exclusion reason codes. |
| `GET /admin/ride-occurrences/{occurrence_id}/candidate-results` | Same diagnostic view for one occurrence. |
| `POST /admin/bookings/{booking_id}/offers` | Offer an eligible driver/vehicle pair. Body: `driver_profile_id`, `vehicle_id`. |
| `POST /admin/ride-occurrences/{occurrence_id}/offers` | Offer an eligible pair for one occurrence. |
| `POST /admin/bookings/{booking_id}/assign` | Admin-confirm an eligible pair. Body: IDs and a required 3–500 character `reason`. |
| `POST /admin/ride-occurrences/{occurrence_id}/assign` | Admin-confirm an eligible pair for one occurrence. |
| `GET /admin/assignments` | Administrative assignments including ranking diagnostics and history. |
| `POST /admin/assignments/{assignment_id}/reassign` | Reassign with an eligible pair and required 3–500 character reason. |

Manual assignment does not bypass the existing candidate-discovery rules: driver account and verification/background clearance, license validity, location freshness/radius, availability, vehicle approval/capacity/capabilities, mandatory accessibility and schedule overlap checks are validated before assignment. Driver and vehicle overlap exclusion constraints remain enforced by PostgreSQL; creation/reassignment also uses the existing transactional locking and eligibility path.

## Lifecycle and history

The existing assignment states are `offered`, `accepted`, `rejected`, `expired`, `cancelled`, `completed`, and `reassignment_required`. Every new transition records an `AssignmentStatusEvent` with previous/current state, timestamp, optional actor and reason. Admin manual assignment/reassignment records the admin and required reason. A driver rejection/expiration/cancellation is retained rather than deleting or reusing an assignment. Reassignment marks the prior accepted assignment `reassignment_required` and creates a distinct replacement offer/assignment record.

The assignment history table is append-only by application convention. It is not backfilled for assignments created before the migration; history begins on the next recorded transition. Status history returned to passenger/driver views omits actor and internal reason.

## Error behavior

Standard errors include `401` unauthenticated, `403` wrong role or prohibited operation, `404` missing or non-owned resource, `409` conflicting/unavailable target or invalid lifecycle/eligibility transition, and `422` invalid request fields. Candidate diagnostics are snapshots, not reservations; final assignment rechecks eligibility transactionally. Internal exceptions are handled by the existing centralized API error handling.

## Migration and verification

The additive migration `8b739bc1de42_assignment_status_history` creates only `assignment_status_events` and its lookup index. It does not drop or rewrite existing ride data.

From `backend/` with the development environment configured:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app tests migrations
```

## Known limitations

- One-time bookings persist their scheduled instant in UTC without the original user-selected timezone, so the API labels these times `UTC`; recurring occurrences use the recurrence's IANA timezone.
- There is no road ETA source; matching distance remains a straight-line geographic approximation.
- Matching outcome/exclusion diagnostics are computed at request time and are not persisted as historical matching runs.
- Existing assignments do not receive synthetic historical events. No trip-start/completion API or dispatch frontend is included in this backend milestone.
- The passenger assignment list is bounded by a single `limit` and does not yet expose cursor pagination.
