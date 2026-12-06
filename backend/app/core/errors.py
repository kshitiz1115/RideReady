import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("mobilitymate.errors")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Expose only allow-listed field names and safe copy. Never return Pydantic's raw
        # errors: they may include submitted values (notably passwords).
        field_messages = {
            "full_name": "Enter your full name.",
            "email": "Enter a valid email address.",
            "phone_number": "Enter a valid phone number in international format, such as +14155550100.",
            "password": "Password does not meet the requirements.",
            "legal_name": "Enter the full legal name.",
            "address": "Enter a complete address.",
            "date_of_birth": "Enter a valid date of birth.",
            "licence_number": "Enter a valid driving licence number.",
            "licence_issuing_country": "Enter the two-letter licence issuing country code.",
            "licence_expiry": "Enter a future licence expiry date.",
            "years_experience": "Enter years of experience from 0 to 70.",
            "emergency_contact_name": "Enter an emergency contact name.",
            "emergency_contact_phone": "Enter a valid international phone number.",
            "registration_number": "Enter a valid vehicle registration number.",
            "registration_region": "Enter a valid registration region.",
            "make": "Enter the vehicle manufacturer.",
            "model": "Enter the vehicle model.",
            "seating_capacity": "Enter a valid seating capacity.",
            "wheelchair_spaces": "Enter a valid wheelchair space count.",
            "weekday": "Choose a weekday from Monday through Sunday.",
            "start_time": "Enter a valid availability start time.",
            "end_time": "Enter an end time after the start time.",
            "document_type": "Choose a supported document type.",
            "verification_status": "Choose a supported review status.",
            "background_status": "Choose a supported background review status.",
        }
        fields: dict[str, str] = {}
        for error in exc.errors():
            field = next((str(part) for part in reversed(error["loc"]) if str(part) in field_messages), None)
            if field:
                fields[field] = field_messages[field]
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": "Please correct the highlighted fields.", "fields": fields}},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "http_error", "message": str(exc.detail)}},
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("request.unhandled_exception", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "An unexpected error occurred."}},
        )
