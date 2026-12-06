# Assignment Tracking and Admin Matching Frontend

## Routes

| Route | Role | Page |
| --- | --- | --- |
| `/passenger/assignments` | Passenger | Assignment summaries with all/assigned/awaiting/cancelled/completed filters. |
| `/passenger/assignments/:targetType/:targetId` | Passenger | Assignment state, journey labels/coordinates, public driver/vehicle data, and status timeline for a booking or an individual occurrence. |
| `/admin/matching` | Admin | Queue overview, real queue-derived counts, no-match count, accepted assignment count, and recent activity. |
| `/admin/matching/:targetType/:targetId` | Admin | Candidate eligibility results and reason-required manual assignment for a booking or individual recurring occurrence. |
| `/admin/assignments` | Admin | Assignment records and available status history with status filtering; accepted records expose the supported reassignment operation. |

Passenger navigation is also available from **My journeys** and the shared header. All route authorization is enforced by the existing `ProtectedRoute`; the backend remains authoritative and the shared `apiRequest` continues to handle JWT refresh.

## API integration

The pages use the existing authenticated API context and TanStack Query. The API contract is typed in `src/features/assignments/types.ts`; query/mutation functions and invalidation are in `src/features/assignments/api.ts`.

- Passenger list: `GET /api/v1/passengers/me/assignments?limit=100`
- One-time ride tracking: `GET /api/v1/bookings/{booking_id}/assignments`
- Occurrence tracking: `GET /api/v1/ride-occurrences/{occurrence_id}/assignments`
- Admin queue: `GET /api/v1/admin/matching-queue?limit=100`
- Candidate eligibility: `GET /api/v1/admin/bookings/{booking_id}/candidate-results` or `GET /api/v1/admin/ride-occurrences/{occurrence_id}/candidate-results`
- Manual assignment: `POST /api/v1/admin/bookings/{booking_id}/assign` or `POST /api/v1/admin/ride-occurrences/{occurrence_id}/assign`, with `driver_profile_id`, `vehicle_id`, and required 3–500 character `reason`.
- Admin history: `GET /api/v1/admin/assignments`
- Reassignment: `POST /api/v1/admin/assignments/{assignment_id}/reassign`, with replacement driver/vehicle IDs and required reason.

Successful manual assignment/reassignment invalidates queue, assignment history and candidate queries where applicable. Duplicate submissions are disabled while the mutation is pending. Consequential assignments require a browser confirmation and the backend rechecks eligibility and reservation conflicts.

## Privacy and display rules

Passenger pages only consume the passenger response schema. They do not show driver contact details, internal scoring, free-text accessibility notes, or administrative audit reasons. Admin candidate name, eligibility, exclusion reasons, distance and score are displayed only when the API supplies them; distance is labeled as the backend's straight-line distance, and score is labeled as a backend-provided score. No ETA, route distance, live GPS, passenger identity or missing vehicle details are fabricated.

The assignment page explicitly indicates that it is status tracking, not live vehicle tracking. Recurring rides are presented as individual generated occurrences, not as parent schedules.

## Known backend limitations

- The matching queue does not expose passenger identifiers or accessibility requirement details; those fields are not invented in the UI.
- Candidate-result responses include driver display name and vehicle ID, but not vehicle make/model/capacity or capability-match breakdown. The selection UI shows the returned IDs and eligibility only.
- Reassignment exists as a command, but there is no replacement-candidate discovery API for an already assigned ride. The admin history offers the command using known driver and vehicle IDs and explains this limitation; the backend validates the submitted pair.
- Admin assignment history returns at most 500 rows and has no server-side pagination/filtering. The UI filters this loaded response locally.
- Legacy assignments may have no status events if they predate the history migration. The page reports missing history rather than synthesizing it.
- One-time booking times are UTC because the backend does not retain the passenger's original timezone; recurring occurrences use the recurrence timezone.
- Assignment responses do not provide live vehicle location or ETA.

## Tests

Unit tests are in `frontend/src/features/assignments/AssignmentPages.test.tsx`. Existing Playwright smoke coverage is in `frontend/e2e/navigation.spec.ts`.

From `frontend/`:

```powershell
npm test
npm run build
npm run test:e2e
```

## Manual testing

1. Start the backend and frontend with a database containing at least one passenger booking, one recurring occurrence, and an admin account.
2. Sign in as a passenger and open **Assignments** or choose **Track assignments** from **My journeys**. Verify unassigned/no-match states, public driver/vehicle details after acceptance, and history. Confirm there is no live-map or ETA claim.
3. Sign in as an admin and open **Matching**. Verify one-time bookings and generated occurrences are labeled separately, and that displayed counts change with actual API data.
4. Review candidate results, including ineligible exclusion reasons. Select an eligible driver/vehicle, provide a reason, and confirm. Attempt an invalid assignment through stale IDs to verify the backend rejects it and the UI presents the error.
5. Open **Assignment history** and inspect event timestamps, actor IDs and reasons. For an accepted assignment, test reassignment only with a known replacement driver/vehicle pair; the backend performs final eligibility checks.
6. Sign in as passenger or driver and open `/admin/matching`; confirm the existing protected-route behavior redirects unauthorized roles.
