# RideReady

An inclusive mobility platform foundation with FastAPI authentication/user management, React login and registration, and PostgreSQL/PostGIS-backed models. Ride booking and other mobility workflows remain out of scope until their milestones.

## Architecture

See [docs/architecture.md](docs/architecture.md). The React application is in `frontend/`, FastAPI and Alembic are in `backend/`, and local PostgreSQL/PostGIS and Redis services are defined by the root Compose file.

## Prerequisites

- Node.js 20.19+ or 22.12+ and npm (required by Vite 7)
- Python 3.11+
- Docker Desktop / Docker Engine with Compose v2 (for PostgreSQL/PostGIS and Redis)

## Local setup

1. Copy `.env.example` to `.env`, set a local `POSTGRES_PASSWORD`, and generate a unique `JWT_SECRET_KEY` of at least 32 bytes. For local plain-HTTP development only, set `AUTH_COOKIE_SECURE=false`; keep Secure cookies enabled in production.
2. Start dependencies: `docker compose up -d postgres redis`.
3. Install the backend and its development dependencies:

   ```powershell
   Set-Location .\backend
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -e ".[dev]"
   ```

4. In a backend terminal, start FastAPI:

   ```powershell
   Set-Location .\backend
   .\.venv\Scripts\Activate.ps1
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. In another terminal, install and start the frontend:

   ```powershell
   Set-Location .\frontend
   npm install
   npm run dev
   ```

6. In a separate backend terminal, start a Celery worker:

   ```powershell
   Set-Location .\backend
   .\.venv\Scripts\Activate.ps1
   celery -A app.tasks.celery_app.celery_app worker --loglevel=INFO --pool=solo
   ```

7. In another backend terminal, start Celery Beat:

   ```powershell
   Set-Location .\backend
   .\.venv\Scripts\Activate.ps1
   celery -A app.tasks.celery_app.celery_app beat --loglevel=INFO
   ```

The worker executes queued tasks; Beat enqueues the configured recurring-occurrence generation, ride matching, subscription renewal, notification outbox, and reminder tasks. Both processes must be running for those scheduled workflows.

The web app is at `http://localhost:5173`; API liveness is at `http://localhost:8000/api/v1/health`. OpenAPI docs are at `/docs`.

The Compose services publish PostgreSQL on host port `5433` and Redis on `6380` to avoid collisions with local Windows services; the containers continue listening internally on `5432` and `6379`. The Windows-host API uses the published ports from `.env`. A backend running on the Compose network should use `POSTGRES_HOST=postgres`, `POSTGRES_PORT=5432`, and `REDIS_URL=redis://redis:6379/0`.

Authentication endpoints and the development caregiver acceptance workflow are described in [docs/authentication-design.md](./docs/authentication-design.md). A new passenger can register at `/register`; login and registration are connected to the API, with refresh tokens kept in HttpOnly cookies.

For a safe local passenger/admin/driver demo setup, see [docs/local-demo-setup.md](docs/local-demo-setup.md).

## Database migrations

From `backend/`, run `alembic upgrade head` after starting PostgreSQL/PostGIS. The RideReady schema and relationship notes are in [docs/database-design.md](./docs/database-design.md). Authentication adds a refresh-session table in a subsequent Alembic revision. Add schema changes through migrations; do not edit the database directly or add seed data to migrations.

## Checks

- Frontend unit tests: `cd frontend && npm test`
- Frontend production build: `cd frontend && npm run build`
- Frontend browser tests: `cd frontend && npx playwright install chromium` (once), then `npm run test:e2e`
- Backend tests: `cd backend && python -m pytest`
- Backend lint: `cd backend && ruff check app tests migrations`

The Vite frontend reads `VITE_API_BASE_URL` at build time from the root `.env`. Celery uses Redis as its broker and result backend. WebSocket endpoints and domain behavior are deferred until a concrete feature requires them.

## Security note

`.env` is ignored by Git. `.env.example` contains development-only placeholder values; use managed secrets and rotate credentials for any shared or deployed environment.
