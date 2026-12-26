"""Provider contract and normalized observation type."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ProviderObservation:
    reference_date: date
    value: Decimal
    currency: str
    unit: str = "PRICE"
    frequency: str = "DAILY"
    external_id: str | None = None
    provider_symbol: str | None = None


class ProviderError(Exception):
    """Raised when a provider cannot return a valid response."""


class MarketDataProvider(Protocol):
    name: str

    def fetch_observations(self, *, symbol: str, start_date: date, end_date: date) -> list[ProviderObservation]:
        """Return normalized observations for one provider symbol and date range."""
