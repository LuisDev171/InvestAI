"""Deterministic validation and quality flags for normalized observations."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from app.integrations.market_data.base import ProviderObservation


@dataclass(frozen=True, slots=True)
class QualityIssue:
    code: str
    message: str
    reference_date: str | None = None


@dataclass(frozen=True, slots=True)
class QualityResult:
    accepted: tuple[ProviderObservation, ...]
    issues: tuple[QualityIssue, ...]
    stale_dates: tuple[date, ...]


def assess_observations(observations: list[ProviderObservation], *, expected_currency: str, as_of: date, stale_after_days: int = 3) -> QualityResult:
    """Reject invalid/future/duplicate rows and flag older daily data as stale."""
    accepted: list[ProviderObservation] = []
    issues: list[QualityIssue] = []
    stale_dates: list[date] = []
    seen: set[tuple[date, str, str]] = set()
    currency = expected_currency.upper()
    for item in observations:
        date_text = item.reference_date.isoformat()
        if not isinstance(item.value, Decimal) or not item.value.is_finite() or item.value <= 0:
            issues.append(QualityIssue("INVALID_VALUE", "O valor deve ser decimal, finito e maior que zero.", date_text))
            continue
        if item.reference_date > as_of:
            issues.append(QualityIssue("FUTURE_DATE", "A observação possui data futura.", date_text))
            continue
        if item.currency.strip().upper() != currency:
            issues.append(QualityIssue("CURRENCY_MISMATCH", "A moeda difere da moeda cadastrada no ativo.", date_text))
            continue
        unit = item.unit.strip().upper()
        frequency = item.frequency.strip().upper()
        if not unit or not frequency:
            issues.append(QualityIssue("INVALID_METADATA", "Unidade e frequência são obrigatórias.", date_text))
            continue
        key = (item.reference_date, frequency, unit)
        if key in seen:
            issues.append(QualityIssue("DUPLICATE_IN_BATCH", "Observação duplicada no mesmo lote.", date_text))
            continue
        seen.add(key)
        accepted.append(ProviderObservation(reference_date=item.reference_date, value=item.value, currency=currency, unit=unit, frequency=frequency, external_id=item.external_id, provider_symbol=item.provider_symbol))
        if (as_of - item.reference_date).days > stale_after_days:
            stale_dates.append(item.reference_date)
    return QualityResult(tuple(accepted), tuple(issues), tuple(stale_dates))
