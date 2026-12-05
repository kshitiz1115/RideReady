# MobilityMate database design

This document describes the first PostgreSQL/PostGIS schema in `backend/app/db/models/`. Models are grouped by domain and imported through `app.db.models` so Alembic sees the complete metadata without route code importing models ad hoc.

## Entity relationship diagram

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    USERS ||--o| PASSENGER_PROFILES : passenger_profile
    USERS ||--o| DRIVER_PROFILES : driver_profile
    USERS ||--o{ CAREGIVER_RELATIONSHIPS : caregiver
    PASSENGER_PROFILES ||--o{ CAREGIVER_RELATIONSHIPS : grants
    PASSENGER_PROFILES ||--o{ ACCESSIBILITY_REQUIREMENTS : requires
    PASSENGER_PROFILES ||--o{ BOOKINGS : requests
    PASSENGER_PROFILES ||--o{ RECURRING_BOOKINGS : schedules
    PASSENGER_PROFILES ||--o{ TRUSTED_CONTACTS : trusts
    PASSENGER_PROFILES ||--o{ EMERGENCY_INCIDENTS : experiences
    DRIVER_PROFILES ||--o{ DRIVER_VERIFICATION_DOCUMENTS : submits
    USERS o|--o{ DRIVER_VERIFICATION_DOCUMENTS : reviews
    DRIVER_PROFILES o|--o{ BOOKINGS : assigned
    VEHICLES o|--o{ BOOKINGS : assigned
    DRIVER_PROFILES o|--o{ RIDE_OCCURRENCES : assigned
    VEHICLES o|--o{ RIDE_OCCURRENCES : assigned
    VEHICLES ||--o{ VEHICLE_CAPABILITY_LINKS : supports
    VEHICLE_CAPABILITIES ||--o{ VEHICLE_CAPABILITY_LINKS : describes
    RECURRING_BOOKINGS ||--o{ RIDE_OCCURRENCES : generates
    RIDE_OCCURRENCES o|--o{ EMERGENCY_INCIDENTS : related_to
    BOOKINGS o|--o{ EMERGENCY_INCIDENTS : related_to
    USERS ||--o{ SUBSCRIPTIONS : holds
    SUBSCRIPTION_PLANS ||--o{ SUBSCRIPTIONS : selected
    SUBSCRIPTIONS ||--o{ INVOICES : billed
    INVOICES ||--o{ PAYMENT_TRANSACTIONS : settled_by
    PAYMENT_TRANSACTIONS o|--o{ PAYMENT_TRANSACTIONS : refunded_by

    USERS {
        uuid id PK
        string email UK
        string phone_number UK
        string password_hash
        enum status
    }
    USER_ROLES {
        uuid user_id PK,FK
        enum role PK
    }
    PASSENGER_PROFILES {
        uuid id PK
        uuid user_id UK,FK
        enum assistance_preference
        text assistance_instructions
    }
    ACCESSIBILITY_REQUIREMENTS {
        uuid id PK
        uuid passenger_profile_id FK
        enum need
        enum mobility_device
    }
    CAREGIVER_RELATIONSHIPS {
        uuid id PK
        uuid passenger_profile_id FK
        uuid caregiver_user_id FK
        enum permission_level
        enum status
    }
    DRIVER_PROFILES {
        uuid id PK
        uuid user_id UK,FK
        string licence_number
        date licence_expiry
        enum verification_status
        enum background_status
    }
    DRIVER_VERIFICATION_DOCUMENTS {
        uuid id PK
        uuid driver_profile_id FK
        string storage_key
        enum document_type
        enum status
    }
    VEHICLES {
        uuid id PK
        string registration_number
        string registration_region
        smallint seating_capacity
        boolean wheelchair_accessible
    }
    VEHICLE_CAPABILITIES {
        uuid id PK
        enum code UK
        string name
    }
    VEHICLE_CAPABILITY_LINKS {
        uuid vehicle_id PK,FK
        uuid capability_id PK,FK
    }
    BOOKINGS {
        uuid id PK
        uuid passenger_profile_id FK
        uuid driver_profile_id FK
        uuid vehicle_id FK
        timestamptz scheduled_at
        geography pickup_location
        geography dropoff_location
        numeric fare_amount
    }
    RECURRING_BOOKINGS {
        uuid id PK
        uuid passenger_profile_id FK
        enum frequency
        jsonb custom_rule
        date starts_on
        date ends_on
        enum status
    }
    RIDE_OCCURRENCES {
        uuid id PK
        uuid recurring_booking_id FK
        uuid driver_profile_id FK
        uuid vehicle_id FK
        timestamptz scheduled_at
        timestamptz pickup_confirmed_at
        timestamptz completed_at
    }
    TRUSTED_CONTACTS {
        uuid id PK
        uuid passenger_profile_id FK
        string full_name
        string phone_number
        integer priority
    }
    EMERGENCY_INCIDENTS {
        uuid id PK
        uuid passenger_profile_id FK
        uuid ride_occurrence_id FK
        enum status
        timestamptz occurred_at
        timestamptz resolved_at
    }
    SUBSCRIPTION_PLANS {
        uuid id PK
        string name UK
        numeric price
        enum billing_cycle
    }
    SUBSCRIPTIONS {
        uuid id PK
        uuid user_id FK
        uuid plan_id FK
        enum status
        timestamptz current_period_start
        timestamptz current_period_end
        timestamptz next_renewal_at
    }
    INVOICES {
        uuid id PK
        uuid subscription_id FK
        string invoice_number UK
        numeric subtotal
        numeric tax_amount
        numeric total_amount
        enum status
    }
    PAYMENT_TRANSACTIONS {
        uuid id PK
        uuid invoice_id FK
        uuid original_transaction_id FK
        enum transaction_type
        numeric amount
        enum status
    }
```

## Entity and relationship notes

- **Users and roles:** `User` owns the shared identity, account status, normalized email, optional phone, and password hash. `UserRoleAssignment` is a composite-key join table so a person can act as passenger, caregiver, driver, and/or administrator without duplicating accounts. Passenger and driver profiles are optional one-to-one extensions of a user.
- **Passenger accessibility:** one `PassengerProfile` has many `AccessibilityRequirement` records. A need is unique per profile; each record can describe a mobility device, wheelchair access, ramp/lift, transfer assistance, and notes. General assistance preference and instructions stay on the profile.
- **Caregivers:** `CaregiverRelationship` links a passenger profile to a caregiver user, with an explicit permission level and pending/active/revoked status. A passenger/caregiver pair can be represented once.
- **Drivers and vehicles:** `DriverProfile` stores only the licence details needed for verification and status tracking. `DriverVerificationDocument` stores a private external `storage_key`, not document bytes. A vehicle can have multiple reusable `VehicleCapability` tags through `VehicleCapabilityLink`.
- **Bookings:** `Booking` represents a one-off scheduled trip. Passenger is required; driver and vehicle remain nullable until assigned. Geography points and readable labels are stored for pickup/drop-off. A `RecurringBooking` is a separate schedule/route definition; `RideOccurrence` stores its generated instance, per-ride assignment, status, pickup confirmation, and completion time. Occurrence generation itself belongs in a future service/task, not in a database trigger.
- **Safety:** each `TrustedContact` belongs to one passenger. An `EmergencyIncident` always references a passenger and may reference either a one-off booking or a recurring ride occurrence (never both); its location and resolution time are optional.
- **Billing:** users may hold multiple subscriptions over time. Each subscription references a plan and has invoices; each invoice may have multiple payment transactions. A refund is a separate transaction linked to its original charge. No payment-card or bank-account details are stored.

## Types, constraints, and indexes

- IDs use UUIDs generated by the application (`uuid4`). Created/updated and event timestamps are timezone-aware `timestamptz`; recurring wall-clock time is paired with an IANA timezone name.
- Domain lifecycle and category fields use named PostgreSQL ENUMs. The migration explicitly removes the MobilityMate-owned enum types on downgrade; it does **not** remove the shared PostGIS extension.
- Email input is stripped and lowercased by the ORM, with a unique functional index on `lower(email)` as the database backstop. Phone numbers use an E.164 check and a unique constraint; PostgreSQL permits multiple null phones.
- Foreign keys encode lifecycle policy: passenger/driver/subscription histories use `RESTRICT`; disposable profile details and capability links use `CASCADE`; reviewer and ride assignments use `SET NULL` to preserve historical records.
- Business checks cover positive seating and interval counts, wheelchair capacity, valid recurrence configuration and date ranges, nonnegative fares/prices/tax, invoice arithmetic, currency shape, valid contact priority, and occurrence timestamp/status consistency.
- Ride pickup/drop-off and emergency locations are PostGIS `geography(POINT, 4326)` with explicit GiST indexes. The coordinate convention is longitude/latitude in the stored point.
- Composite indexes support common passenger/driver schedules, ride status/time queues, caregiver lookup, subscription renewal, invoice due state, and emergency history. Unique keys protect role assignment, profiles, caregiver pairs, licences within issuing country, vehicle registrations within region, and occurrence schedule instances.
- `Numeric(12, 2)` is used for fares and billing amounts and maps to Python `Decimal`, never floating point.
- Passwords are represented only by `password_hash`; this schema does not implement hashing/authentication APIs. Licence numbers remain sensitive personal data and must be access-restricted; document files must be kept in private storage. The schema does not claim application-level field encryption.
- A refund transaction must reference its original charge. The maximum cumulative refund versus charge is a cross-row invariant and must be checked by the future billing service/transaction boundary; it is not safely expressible as a simple row `CHECK` constraint.

## Migrations and local testing

1. Copy `.env.example` to `.env` and set a local database password. Do not commit `.env`.
2. Start the local dependencies from the repository root with `docker compose up -d postgres redis` and wait for both health checks.
3. From `backend/`, activate the local virtual environment and run `alembic upgrade head`. The initial revision enables PostGIS with `CREATE EXTENSION IF NOT EXISTS postgis`, then creates the MobilityMate tables, ENUMs, constraints, and indexes. Alembic autogeneration is filtered to the application metadata so extension-owned tables are never treated as application tables.
4. Run `python -m pytest` from `backend/`. Database model tests require PostgreSQL/PostGIS and `ENVIRONMENT=development`; each test runs in an outer transaction and rolls it back. They fail rather than silently substituting SQLite or skipping database use.
5. To verify a downgrade in a disposable/development database, run `alembic downgrade base`; to restore the schema, run `alembic upgrade head`. Downgrade drops MobilityMate tables and named ENUMs but intentionally retains PostGIS.

No seed rows are inserted by migrations.
