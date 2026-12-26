"""Deterministic demo provider. It does not contact any external service."""
from datetime import date, timedelta
from decimal import Decimal
from app.integrations.market_data.base import ProviderError, ProviderObservation


class MockMarketDataProvider:
    name = "InvestAI deterministic mock"

    def fetch_observations(self, *, symbol: str, start_date: date, end_date: date) -> list[ProviderObservation]:
        normalized_symbol = symbol.strip().upper()
        if not normalized_symbol:
            raise ProviderError("O símbolo do ativo não pode ficar vazio.")
        if start_date > end_date:
            raise ProviderError("A data inicial não pode ser posterior à data final.")
        if (end_date - start_date).days > 366:
            raise ProviderError("O intervalo máximo permitido para a demonstração é de 366 dias.")
        observations: list[ProviderObservation] = []
        current = start_date
        while current <= end_date:
            if current.weekday() < 5:
                # Valor fictício e determinístico, destinado somente a testes e demonstrações.
                value = Decimal("100.00") + Decimal(current.toordinal() % 137) / Decimal("10")
                observations.append(ProviderObservation(reference_date=current, value=value.quantize(Decimal("0.01")), currency="BRL", unit="PRICE", frequency="DAILY", external_id=f"MOCK-{normalized_symbol}-{current.isoformat()}", provider_symbol=normalized_symbol))
            current += timedelta(days=1)
        return observations
