"""Controlled ingestion orchestration with atomic quote persistence."""
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.market_data.base import MarketDataProvider, ProviderError
from app.integrations.market_data.mock import MockMarketDataProvider
from app.models.asset import Asset
from app.models.data_source import DataSource
from app.models.market_quote import MarketQuote
from app.modules.market_data.quality import assess_observations
from app.security.provider_resilience import (
    ProviderResilienceUnavailable,
    RedisProviderResilience,
)


def _is_duplicate_observation(exc: IntegrityError) -> bool:
    original = str(getattr(exc, "orig", exc)).lower()
    return (
        "uq_market_quotes_observation" in original
        or "market_quotes.asset_id, market_quotes.data_source_id, market_quotes.reference_date, market_quotes.frequency, market_quotes.unit" in original
        or "unique constraint failed: market_quotes.asset_id, market_quotes.data_source_id, market_quotes.reference_date, market_quotes.frequency, market_quotes.unit" in original
    )


class MarketDataIngestionService:
    def __init__(
        self,
        db: Session,
        resilience: RedisProviderResilience,
        provider: MarketDataProvider | None = None,
    ):
        self.db = db
        self.resilience = resilience
        self.provider = provider or MockMarketDataProvider()

    def _fetch_with_resilience(self, *, symbol: str, start_date: date, end_date: date):
        provider_key = self.provider.name
        try:
            permit = self.resilience.acquire(provider_key)
        except ProviderResilienceUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Proteção do provedor indisponível; ingestão bloqueada.",
            ) from exc

        if not permit.allowed:
            if permit.circuit_state == "rate_limited":
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Limite de chamadas do provedor atingido.",
                    headers={"Retry-After": "1"},
                )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Circuit breaker aberto ou em recuperação; ingestão temporariamente bloqueada.",
                headers={"Retry-After": "1"},
            )

        try:
            observations = self.provider.fetch_observations(
                symbol=symbol, start_date=start_date, end_date=end_date
            )
        except ProviderError as exc:
            try:
                self.resilience.record_failure(provider_key, permit)
            except ProviderResilienceUnavailable as guard_exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Não foi possível registrar a falha do provedor; ingestão bloqueada.",
                ) from guard_exc
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            try:
                self.resilience.record_failure(provider_key, permit)
            except ProviderResilienceUnavailable as guard_exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Não foi possível registrar a falha do provedor; ingestão bloqueada.",
                ) from guard_exc
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Falha ao consultar o provedor de dados.",
            ) from exc

        try:
            self.resilience.record_success(provider_key, permit)
        except ProviderResilienceUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Não foi possível confirmar o estado de proteção do provedor.",
            ) from exc
        return observations

    def ingest(
        self,
        *,
        asset_id: int,
        data_source_id: int,
        symbol: str,
        start_date: date,
        end_date: date,
    ):
        asset = self.db.scalar(
            select(Asset).where(Asset.id == asset_id, Asset.is_active.is_(True))
        )
        if asset is None:
            raise HTTPException(status_code=404, detail="Ativo inexistente ou inativo.")
        source = self.db.scalar(
            select(DataSource).where(
                DataSource.id == data_source_id, DataSource.is_active.is_(True)
            )
        )
        if source is None:
            raise HTTPException(
                status_code=404, detail="Fonte de dados inexistente ou inativa."
            )
        if (
            source.provider_type.strip().upper() != "MOCK"
            or not isinstance(self.provider, MockMarketDataProvider)
        ):
            raise HTTPException(
                status_code=422,
                detail="Nesta etapa, a ingestão automática está habilitada somente para fontes MOCK.",
            )

        if not symbol.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="O símbolo do ativo não pode ficar vazio.",
            )

        observations = self._fetch_with_resilience(
            symbol=symbol, start_date=start_date, end_date=end_date
        )
        quality = assess_observations(
            observations, expected_currency=asset.currency, as_of=date.today()
        )
        stale = set(quality.stale_dates)
        inserted = duplicates = 0

        try:
            for observation in quality.accepted:
                quote = MarketQuote(
                    asset_id=asset.id,
                    data_source_id=source.id,
                    reference_date=observation.reference_date,
                    value=observation.value,
                    currency=observation.currency,
                    unit=observation.unit,
                    frequency=observation.frequency,
                    data_status=(
                        "STALE"
                        if observation.reference_date in stale
                        else "UNVERIFIED"
                    ),
                    external_id=observation.external_id,
                    provider_symbol=observation.provider_symbol,
                )
                try:
                    # Each savepoint isolates a duplicate race while the outer
                    # transaction commits all successful rows as one unit.
                    with self.db.begin_nested():
                        self.db.add(quote)
                        self.db.flush()
                    inserted += 1
                except IntegrityError as exc:
                    if _is_duplicate_observation(exc):
                        duplicates += 1
                        continue
                    raise
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return {
            "provider": self.provider.name,
            "asset_id": asset.id,
            "data_source_id": source.id,
            "received": len(observations),
            "inserted": inserted,
            "duplicates": duplicates,
            "rejected": len(quality.issues),
            "stale": len(stale),
            "issues": [
                {
                    "code": issue.code,
                    "message": issue.message,
                    "reference_date": issue.reference_date,
                }
                for issue in quality.issues
            ],
        }
