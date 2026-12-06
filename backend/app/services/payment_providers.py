"""Isolated payment-provider contract and explicitly non-production simulator."""

from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from typing import Protocol

from app.core.config import get_settings
from app.db.models.enums import PaymentStatus


@dataclass(frozen=True)
class ProviderResult:
    status: PaymentStatus
    reference: str
    failure_code: str | None = None
    failure_description: str | None = None
    simulated: bool = False


class PaymentProvider(Protocol):
    name: str

    def charge(self, amount: Decimal, currency: str, idempotency_key: str) -> ProviderResult: ...

    def refund(
        self, original_reference: str | None, amount: Decimal, currency: str, idempotency_key: str
    ) -> ProviderResult: ...


class SimulatedPaymentProvider:
    """Deterministic local provider. It neither contacts nor charges a gateway."""

    name = "simulated"

    def __init__(self, outcome: str) -> None:
        self.outcome = outcome

    @staticmethod
    def _reference(prefix: str, key: str) -> str:
        digest = sha256(key.encode("utf-8")).hexdigest()[:28]
        return f"{prefix}_{digest}"

    def charge(self, amount: Decimal, currency: str, idempotency_key: str) -> ProviderResult:
        del amount, currency
        status = PaymentStatus(self.outcome)
        failed = status is PaymentStatus.FAILED
        return ProviderResult(
            status=status,
            reference=self._reference("sim_charge", idempotency_key),
            failure_code="SIMULATED_DECLINE" if failed else None,
            failure_description="Simulated payment was declined." if failed else None,
            simulated=True,
        )

    def refund(
        self, original_reference: str | None, amount: Decimal, currency: str, idempotency_key: str
    ) -> ProviderResult:
        del original_reference, amount, currency
        status = PaymentStatus(self.outcome)
        failed = status is PaymentStatus.FAILED
        return ProviderResult(
            status=status,
            reference=self._reference("sim_refund", idempotency_key),
            failure_code="SIMULATED_REFUND_FAILURE" if failed else None,
            failure_description="Simulated refund failed." if failed else None,
            simulated=True,
        )


def get_payment_provider() -> PaymentProvider:
    settings = get_settings()
    if settings.billing_payment_provider != "simulated":
        raise RuntimeError("Configured payment provider is unavailable.")
    return SimulatedPaymentProvider(settings.billing_simulated_outcome)
