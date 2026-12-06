# MobilityMate Authentication and User Management

## Architecture

Authentication is implemented as FastAPI route modules backed by the existing SQLAlchemy `User`, `UserRoleAssignment`, `PassengerProfile`, and `CaregiverRelationship` tables. `RefreshTokenSession` is the only new entity. Password hashing and token operations live in core utilities and auth services; reusable dependencies resolve the active user, enforce roles, apply rate limits, and authorize caregiver access. The frontend keeps access tokens in memory and never reads the HttpOnly refresh cookie.

Public registration always creates an active passenger account, one passenger profile, and exactly the passenger role. There is no public role assignment input. An administrator can create a pending driver profile and approve it only after license verification and a cleared background check; the driver role is assigned only on approval. Administrator accounts are bootstrapped operationally and are never self-assignable. Caregiver role assignment happens only when the invited account accepts a pending relationship.

## Token lifecycle

1. Login verifies the password and account status, returns a short-lived signed JWT access token, and sets an opaque random refresh token in an HttpOnly cookie.
2. The refresh token is stored in PostgreSQL only as a SHA-256 digest. A separate CSRF token is also stored as a digest; the browser sends the readable CSRF cookie value in `X-CSRF-Token` for refresh and logout.
3. Refresh locks the presented session row, revokes it, and issues a new refresh token in the same token family. Presenting a previously rotated token revokes the still-active members of that family.
4. Logout revokes the current refresh session and clears both cookies. Access JWTs remain valid until their short expiry; endpoints needing immediate invalidation should also require active account status.

JWTs use HS256 and validate signature, expiry, issuer, audience, subject, and token type. Role claims are generated from the database at issuance; authorization dependencies use current database role assignments rather than trusting frontend state.

## Password security

Passwords are hashed with Argon2id (`argon2-cffi`), using memory-hard parameters and no reversible encryption. The API validates a 12–128 character password with uppercase, lowercase, numeric, and symbol characters. Plaintext passwords are used only during request verification and are never persisted or logged. Login failures return a generic credential error.

## Roles and caregiver authorization

Supported roles are passenger, driver, caregiver, and admin. Public account creation only assigns passenger. User/profile patch schemas reject extra fields, including role/status changes. `require_roles` and `active_user` are reusable backend dependencies.

A passenger can create a pending caregiver request by the caregiver's registered email. Only that matched account can accept or reject the request. Rejection uses the existing `REVOKED` relationship status; no extra enum/table is introduced. Acceptance assigns the caregiver role. A caregiver receives no access until acceptance, and passenger data is returned only for an active relationship with a permission appropriate to the operation. A view-only caregiver cannot edit the passenger profile. The development flow does not send invitation emails; create the target account first, then request access by its registered email.

## API endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/register` | Create passenger account and profile |
| POST | `/api/v1/auth/login` | Verify credentials; return access token and set refresh/CSRF cookies |
| POST | `/api/v1/auth/refresh` | CSRF-protected refresh rotation |
| POST | `/api/v1/auth/logout` | CSRF-protected refresh-session revocation and cookie clearing |
| GET | `/api/v1/auth/me` | Return authenticated user summary |
| GET/PATCH | `/api/v1/users/me` | Read/update own identity profile |
| GET/PATCH | `/api/v1/users/me/passenger-profile` | Read/update own passenger preferences; a supplied accessibility list replaces the list |
| GET/PATCH | `/api/v1/users/{user_id}/passenger-profile` | Caregiver access when approved and permitted |
| POST | `/api/v1/caregiver-relationships` | Passenger requests caregiver relationship by email |
| POST | `/api/v1/caregiver-relationships/{id}/decision` | Target caregiver accepts/rejects request |
| POST | `/api/v1/admin/drivers/onboarding` | Admin provisions a candidate's pending driver profile |
| POST | `/api/v1/admin/drivers/{profile_id}/decision` | Admin approves/rejects verification; approval requires cleared background status |

Pydantic schemas exclude password hashes, refresh-token hashes, document storage keys, and authentication internals from responses.

## Configuration and local development

Copy `.env.example` to `.env`, generate a unique random `JWT_SECRET_KEY` of at least 32 bytes, and configure database, Redis, and CORS origins. For local plain-HTTP development only, set `AUTH_COOKIE_SECURE=false`; production must keep Secure cookies enabled. The HttpOnly refresh cookie defaults to `SameSite=Lax` and `/api/v1/auth`; the readable CSRF cookie uses `/` so the frontend can echo it in a header. Cookie behavior can be configured with `AUTH_COOKIE_SAMESITE`, `AUTH_COOKIE_PATH`, and `AUTH_COOKIE_DOMAIN`. For sibling frontend/API subdomains, set the cookie domain to their common parent (for example `.mobilitymate.example`) so the browser frontend can read the CSRF cookie. Independent frontend/API domains are not supported by this double-submit-cookie setup without a shared cookie domain. If the frontend and API are cross-site, configure `SameSite=None` with Secure cookies and exact CORS origins.

`ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS`, `JWT_ISSUER`, and `JWT_AUDIENCE` configure token policy. `AUTH_RATE_LIMIT` and `AUTH_RATE_WINDOW_SECONDS` configure Redis-backed per-IP limits on registration, login, and refresh. Redis unavailability returns a service-unavailable response for those endpoints rather than silently disabling rate limiting.

From `backend/`, apply schema changes with `alembic upgrade head`; use `alembic downgrade -1` to revert the authentication migration. Run database-backed tests only against the dedicated/development PostgreSQL database after migrating. Never point test settings at production.

## Security considerations and current boundaries

- Browser access tokens live only in memory; the refresh token is never exposed to JavaScript or localStorage.
- Refresh and logout enforce a CSRF double-submit check bound to a per-session server-stored digest.
- Rate limits currently key on client IP and endpoint. Deploy behind a trusted proxy only when forwarded client addresses are configured safely.
- Email ownership verification, password reset, MFA, invitation delivery, device/session administration, and login alerts are not implemented in this milestone.
- The profile APIs do not expose sensitive driver-verification documents or license numbers. Driver approval is admin-only and depends on the administrator's out-of-band document/background review; administrator bootstrap remains an operational step, not a public endpoint.
- Refresh revocation does not invalidate already-issued access tokens before their expiry; account status and database-backed role checks remain enforced for protected APIs.
