from fastapi import APIRouter

from app.api.v1.routes.admin import router as admin_router
from app.api.v1.routes.assignments import router as assignments_router
from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.billing import router as billing_router
from app.api.v1.routes.bookings import router as bookings_router
from app.api.v1.routes.drivers import router as drivers_router
from app.api.v1.routes.emergency import router as emergency_router
from app.api.v1.routes.health import router as health_router
from app.api.v1.routes.notifications import router as notifications_router
from app.api.v1.routes.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(admin_router)
api_router.include_router(drivers_router)
api_router.include_router(emergency_router)
api_router.include_router(bookings_router)
api_router.include_router(assignments_router)
api_router.include_router(billing_router)
api_router.include_router(notifications_router)
