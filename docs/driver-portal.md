# MobilityMate Driver Portal

## Routes and access

The authenticated `driver` role can access:

- `/driver/dashboard` — verification, vehicle count, availability, active offer count, schedule, and accepted upcoming assignments.
- `/driver/offers` — current offers, response deadline, accept/reject actions.
- `/driver/assignments` — accepted assignments returned by the backend (currently upcoming only).
- `/driver/assignments/:assignmentId` — a detail view resolved from the current offer and upcoming-assignment responses.

These routes use the shared `ProtectedRoute` role guard and server-side driver endpoints. A driver without a profile gets the backend's authorization error; verification-ineligible profiles see a restricted state. The existing `/driver` route remains the driver application, vehicle, document, and availability-schedule management workflow. Passenger booking and admin operations remain separate.

## API integration

Requests use `AuthContext.apiRequest`, preserving the centralized bearer-token and refresh flow. TanStack Query owns the server state and invalidates offer/assignment/profile queries after mutations.

| Action | Existing endpoint | Actual response |
|---|---|---|
| Load profile and weekly schedule | `GET /api/v1/drivers/me` | Driver profile, verification/background statuses, availability, schedules |
| Load driver's vehicles | `GET /api/v1/drivers/me/vehicles` | The driver's vehicle records and verification/capability fields |
| Load offers | `GET /api/v1/drivers/me/assignment-offers` | Only this driver's unexpired `OFFERED` assignments |
| Accept offer | `POST /api/v1/drivers/me/assignments/{assignment_id}/accept` | Updated assignment |
| Reject offer | `POST /api/v1/drivers/me/assignments/{assignment_id}/reject` | Updated assignment; optional `{ "reason": "..." }` |
| Load accepted upcoming rides | `GET /api/v1/drivers/me/assignments` | This driver's accepted assignments ending now or later |
| Set availability | `PATCH /api/v1/drivers/me/availability` | Updated profile; request `{ "is_available": boolean, "unavailable_until": null }` |

The endpoints are mounted under `/api/v1` by the existing API application. Offer/assignment ownership is enforced by the backend. The frontend disables repeated mutation submission while a request is pending and rechecks offer expiry while the page is open. The accept/reject confirmation and rejection-reason controls do not grant or change roles.

## Workflow and restrictions

1. A driver account must already be provisioned and authorized by the existing driver onboarding/approval workflow.
2. Offers are fetched for the authenticated driver's own profile. The backend excludes expired offers and limits the result to `OFFERED`.
3. Accept or reject sends the assignment ID to the driver's own response endpoint. The backend verifies ownership and approval; client-side checks are only for clear user experience.
4. Accepted, future/current assignments appear in My Assignments. There are no trip-start or trip-completion controls because no driver APIs for those actions exist.
5. Availability can be changed only for a verified profile; the backend remains authoritative and can return 403.

Assignment cards include the identifiers, status, time window and matching vehicle label when that vehicle is in the driver's own vehicle response. Passenger identity and sensitive profile information are not requested or displayed.

## Known backend limitations

The current `AssignmentRead` schema contains assignment/booking-or-occurrence IDs, driver/vehicle IDs, status, timestamps, expiry, response/rejection/cancellation fields and matching score metadata. It does **not** contain pickup/drop-off locations, passenger count, accessibility requirements, assistance instructions, or a passenger-safe journey summary. The driver portal explicitly states this when displaying offers/details and tells drivers to contact operations for needed information; it does not fabricate journey information. This means the requested accessibility requirements cannot yet be made visible to drivers and operational use should wait until a safe journey-detail response is added server-side.

The offers endpoint returns only unexpired offers, and the assignments endpoint returns only accepted upcoming assignments. The backend currently does not expose expired offers, rejected/completed assignment history, or an assignment-by-ID detail endpoint for drivers. Therefore expired-in-page feedback is transient, and detail pages resolve from the current offer/upcoming lists only. No driver history is fabricated.

No backend or database changes were needed for this frontend milestone. No document download or passenger-sensitive data endpoints are used.

## Local verification workflow

Start the existing API and frontend using the repository instructions. Sign in as an administrator to approve a driver and vehicle using the existing admin workflow, sign in as that driver, then let an administrator generate and offer a booking/occurrence through the existing matching operations. Use the driver portal to review and accept/reject. The current response schema omits journey/accessibility fields, as noted above. A populated offer/assignment flow requires legitimate backend records and cannot be verified by static frontend fixtures alone.
