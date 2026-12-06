# Driver and vehicle management

## Workflow and authorization

An active MobilityMate account submits its own driver application at `POST /api/v1/drivers/me/application`. The endpoint creates the existing `DriverProfile` and starts it in `pending` review; it **does not** add a `driver` role. An administrator reviews the application and can set it to `under_review`, `verified` (approved), `rejected`, or `suspended`. Approval adds the driver role only after the background status is `cleared`; rejection or suspension removes it. Reactivation uses the same admin-only verified decision. The older admin-provisioned onboarding endpoint remains for compatibility and uses the same profile and approval logic.

The storage enum is shared with other verification models, so API state names map to the milestone terminology as follows: `pending` means `PENDING_REVIEW`; `verified` means `APPROVED`. `not_submitted`, `under_review`, `rejected`, and `suspended` map directly. No public registration path can assign driver or administrator roles.

Driver application, vehicle, document, and availability endpoints are authenticated. Profiles and documents can only be read by their owning driver or an administrator. The admin router requires the existing `ADMIN` role on every operation. Drivers may manage multiple vehicles; newly registered vehicles are inactive until administrator approval. Weekly schedules use ISO weekdays (Monday `0` through Sunday `6`) and local wall-clock hours. Availability can be disabled until a timezone-aware instant.

## API endpoints

| Method | Path | Purpose / access |
| --- | --- | --- |
| `POST` | `/api/v1/drivers/me/application` | Submit a driver application (active account) |
| `GET` | `/api/v1/drivers/me` | Read own driver profile and review feedback |
| `PATCH` | `/api/v1/drivers/me/application` | Update and resubmit a rejected/not-submitted application |
| `POST` | `/api/v1/drivers/me/documents?document_type=...` | Upload a PDF, JPEG, or PNG as the raw request body; vehicle documents also require `vehicle_id` |
| `GET` | `/api/v1/drivers/me/documents` | List own document metadata and decisions |
| `GET` | `/api/v1/drivers/me/documents/{id}` | Download own private document |
| `GET` | `/api/v1/drivers/me/vehicles` | List own vehicles |
| `POST` | `/api/v1/drivers/me/vehicles` | Register a vehicle (approved driver) |
| `PATCH` | `/api/v1/drivers/me/availability` | Change available state / temporary unavailability (approved driver) |
| `PUT` | `/api/v1/drivers/me/availability/schedule` | Replace weekly working schedule (approved driver) |
| `GET` | `/api/v1/admin/drivers` | List applications, documents, vehicles, and audit history (admin) |
| `POST` | `/api/v1/admin/drivers/{id}/review` | Review, approve, reject, suspend, or reactivate a driver (admin) |
| `POST` | `/api/v1/admin/drivers/{id}/decision` | Legacy approval endpoint (admin) |
| `POST` | `/api/v1/admin/documents/{id}/review` | Verify or reject a document, with reason (admin) |
| `GET` | `/api/v1/admin/documents/{id}/content` | Privately download a submitted document (admin) |
| `POST` | `/api/v1/admin/vehicles/{id}/review` | Verify, reject, or suspend a vehicle (admin) |
| `PATCH` | `/api/v1/admin/drivers/{id}/availability` | Override a driver's availability (admin) |

Vehicle `capabilities` accepts codes from `VehicleCapabilityCode`, including `wheelchair_ramp`, `wheelchair_lift`, `wheelchair_securement`, `step_free_entry`, `assisted_entry`, `extra_luggage_space`, and the existing assistance codes. `wheelchair_accessible` remains a separate boolean; wheelchair space count must not exceed seating capacity. Registration numbers are normalized to uppercase and unique within their registration region.

## Private document storage

Documents are not stored in PostgreSQL or under the frontend's public assets. The API accepts raw `application/pdf`, `image/jpeg`, or `image/png` bodies, checks file signatures, and enforces the configured size limit. Filenames are generated from random UUIDs; the database holds a private storage key, type, status, content type, byte count, review actor/time, and optional rejection reason. API responses never return the storage key or a public URL. Downloads go through authenticated driver/admin routes with an ownership check. Vehicle-specific documents reference the driver's vehicle.

Configure `DRIVER_DOCUMENT_STORAGE_PATH` to a private directory on persistent storage with access restricted to the API service. The default is `../var/driver-documents` relative to the backend process working directory. Configure `DRIVER_DOCUMENT_MAX_BYTES` (default 10 MiB) to set the upload limit. Back up this directory separately from PostgreSQL. This foundation does not include malware scanning, cloud object storage, encryption-at-rest key management, or external government/licence verification; those should be added before production use.

## Schema and migrations

This milestone extends the existing `driver_profiles`, `driver_verification_documents`, and `vehicles` tables instead of creating parallel onboarding entities. It adds `driver_availability_schedules` and `driver_audit_events`, private vehicle-document references and review metadata, driver application and availability fields, vehicle ownership/verification fields, and database checks for experience, emergency phone format, file size, and schedule ranges. PostgreSQL enums receive additive labels; existing records are backfilled to safe defaults. Downgrade drops the new checks, columns/tables, and the new vehicle status enum; PostgreSQL enum labels added to existing types are intentionally retained because removing enum values requires rebuilding dependent columns.

Run from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic downgrade -1
```

Do not apply schema changes manually. The migration is transactional on PostgreSQL.

## Frontend

- `/driver` is available to signed-in users so passengers can apply and applicants can see review feedback; driver-only actions are protected by the API.
- `/admin/drivers` is protected by both a frontend admin-role route and server-side admin authorization.
- The driver workspace supports application submission/resubmission, private document upload, vehicle registration, approval status, availability controls, temporary unavailability, and weekly work hours.
- The operations console lists application details and audit events, downloads documents through authenticated API requests, reviews documents and vehicles, and approves/rejects/suspends/reactivates drivers.

The frontend role gate is only a usability feature. All permissions are enforced by FastAPI using persisted user roles and resource ownership.
