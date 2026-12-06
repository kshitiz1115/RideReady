# Passenger booking frontend

## Routes

- `/dashboard` — passenger greeting, next ride, recent history, recurring schedules, and shortcuts.
- `/book` — request a one-time ride and review its booking reference after successful creation.
- `/book/recurring` — create daily, weekly, monthly, or custom recurring schedules.
- `/journeys` — tabs for upcoming, past/cancelled, and recurring rides.
- `/journeys/:bookingId` — booking detail, accessibility information, and passenger cancellation.
- `/journeys/recurring/:recurringId` — schedule controls and generated occurrence list/actions.

Booking routes are protected by the existing passenger-role route guard. The backend remains authoritative for identity, ownership, roles, validation, and cancellation eligibility.

## API and state management

Pages use the existing `AuthContext.apiRequest`, which attaches the in-memory access token, includes cookies, and retries a `401` through the existing refresh-token flow. Refresh tokens remain in secure HttpOnly cookies. TanStack Query owns server state and deduplicates/refetches requests. Booking mutations invalidate booking, history, upcoming, recurring schedule, and occurrence query families as appropriate.

Integrated backend APIs:

- `GET /bookings/upcoming`, `GET /bookings/history`, `GET /bookings/{id}`
- `POST /bookings`, `POST /bookings/{id}/cancel`
- `GET /recurring-bookings`, `POST /recurring-bookings`
- `POST /recurring-bookings/{id}/pause|resume|cancel`
- `GET /recurring-bookings/{id}/occurrences`
- `POST /ride-occurrences/{id}/skip|cancel`

Request and response shapes match the existing Pydantic booking schemas. The forms collect place labels plus latitude/longitude because no geocoding or place-search endpoint exists. One-time schedule times are converted from the user's local browser time to an ISO UTC instant; recurring schedules send the browser's IANA time zone with a local departure time.

Accessibility choices use the existing passenger need codes and wheelchair/mobility fields. A general assistance instruction is sent separately. No unsupported step-free/assisted-entry vehicle promise is made.

## UX and errors

The dashboard and journeys pages have loading, error/retry, and empty states. Forms validate required fields, time/date rules, coordinate ranges, passenger count, interval bounds, and recurrence day selection before sending. API validation and permission errors are shown without replacing backend validation. Cancellation and recurrence changes use confirmation dialogs; cancellation/skip actions require a reason. Historical rows are not deleted. The UI states clearly that created ride requests are not driver-assigned.

Recurring responses currently expose only schedule labels, frequency, dates, time zone, status, and passenger count. They do not return coordinates, accessibility snapshots, assistance instructions, or the cutoff configuration, so recurring detail screens avoid claiming those values are available. The existing backend accepts a reason when cancelling a recurring parent, but does not persist a parent-level cancellation-reason field; when cancellation also cancels generated future occurrences, their occurrence rows do retain the reason. Cancellation cutoffs are enforced by the backend and eligibility is checked when a request is submitted. The API does not currently provide pagination; the UI renders all returned results.

## Manual testing

Start PostgreSQL/Redis and the FastAPI server, then run `npm run dev` from `frontend/`. Sign in as an active passenger and test booking creation, cancellation, recurring schedule changes, and occurrence actions. The backend's Celery Beat worker must be running for recurring occurrences to appear automatically; otherwise, an administrator must trigger the existing occurrence-generation endpoint. No driver matching or assignment is implemented in this milestone.
