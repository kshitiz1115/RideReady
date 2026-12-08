from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "RideReady API"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "mobilitymate"
    postgres_user: str = "mobilitymate"
    postgres_password: str
    redis_url: str = "redis://localhost:6380/0"
    jwt_secret_key: str
    jwt_issuer: str = "mobilitymate-api"
    jwt_audience: str = "mobilitymate-client"
    access_token_minutes: int = 10
    refresh_token_days: int = 30
    auth_cookie_secure: bool = True
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_domain: str | None = None
    auth_cookie_path: str = "/api/v1/auth"
    auth_rate_limit: int = 10
    auth_rate_window_seconds: int = 60
    driver_document_storage_path: Path = Path("../var/driver-documents")
    driver_document_max_bytes: int = 10 * 1024 * 1024
    booking_occurrence_horizon_days: int = 60
    booking_cancellation_cutoff_minutes: int = 60
    booking_occurrence_generation_interval_seconds: int = 900
    matching_pickup_radius_meters: int = 25000
    matching_default_ride_duration_minutes: int = 90
    matching_offer_expiry_minutes: int = 5
    matching_generation_interval_seconds: int = 60
    matching_distance_weight: float = 1.0
    matching_experience_weight: float = 0.15
    matching_qualification_weight: float = 0.25
    matching_location_max_age_minutes: int = 120
    billing_payment_provider: Literal["simulated"] = "simulated"
    billing_simulated_outcome: Literal["succeeded", "failed", "pending"] = "succeeded"
    billing_grace_period_days: int = 7
    billing_retry_delays_days: list[int] = [1, 3, 5]
    billing_renewal_interval_seconds: int = 3600
    notification_outbox_interval_seconds: int = 15
    notification_reminder_interval_seconds: int = 900
    notification_reminder_window_minutes: int = 60
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    email_from_address: str | None = None

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if len(self.jwt_secret_key.encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes.")
        if self.environment.lower() in {"production", "prod"} and not self.auth_cookie_secure:
            raise ValueError("AUTH_COOKIE_SECURE must be enabled in production.")
        if self.driver_document_max_bytes <= 0:
            raise ValueError("DRIVER_DOCUMENT_MAX_BYTES must be greater than zero.")
        if (
            self.booking_occurrence_horizon_days < 1
            or self.booking_cancellation_cutoff_minutes < 0
            or self.booking_occurrence_generation_interval_seconds < 60
        ):
            raise ValueError("Booking scheduling settings are out of range.")
        if (
            self.matching_pickup_radius_meters <= 0
            or self.matching_default_ride_duration_minutes <= 0
        ):
            raise ValueError("Matching radius and default ride duration must be positive.")
        if (
            self.matching_offer_expiry_minutes <= 0
            or self.matching_generation_interval_seconds < 30
        ):
            raise ValueError("Matching offer and scheduling settings are out of range.")
        if self.matching_location_max_age_minutes <= 0:
            raise ValueError("Driver location freshness must be positive.")
        if not 0 < self.matching_distance_weight <= 1:
            raise ValueError("The distance ranking weight must be between zero and one.")
        if self.matching_experience_weight < 0 or self.matching_qualification_weight < 0:
            raise ValueError("Matching ranking weights cannot be negative.")
        if self.billing_grace_period_days < 0 or self.billing_renewal_interval_seconds < 60:
            raise ValueError("Billing grace and renewal scheduling settings are out of range.")
        if any(delay < 1 for delay in self.billing_retry_delays_days):
            raise ValueError("Billing retry delays must be positive day counts.")
        if (
            self.environment.lower() in {"production", "prod"}
            and self.billing_payment_provider == "simulated"
        ):
            raise ValueError("The simulated payment provider cannot be enabled in production.")
        if (
            self.notification_outbox_interval_seconds < 5
            or self.notification_reminder_interval_seconds < 60
        ):
            raise ValueError("Notification task intervals are out of range.")
        if self.environment.lower() in {"production", "prod"} and not all(
            (self.smtp_host, self.email_from_address)
        ):
            raise ValueError("Production requires a configured SMTP email provider.")
        return self

    @computed_field
    @property
    def database_url(self) -> str:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
