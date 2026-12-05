# Foundation architecture

- `frontend/`: accessible React SPA. Routes compose shared layout and page components; TanStack Query is configured at the application boundary for future server state.
- `backend/app/api/`: versioned HTTP surface; handlers stay thin and health is a liveness endpoint.
- `backend/app/core/`: runtime configuration, structured request logging, and shared error responses.
- `backend/app/db/`: SQLAlchemy 2.x declarative base, engine, and session factory. Alembic owns schema evolution in `backend/migrations/`.
- `infrastructure/`: local dependency/container documentation; compose configuration stays at repository root for easy discovery.

PostGIS is enabled by the database image, but geographic domain models and migrations are intentionally deferred. Redis is provisioned but not connected to application logic until a real use case is introduced.
