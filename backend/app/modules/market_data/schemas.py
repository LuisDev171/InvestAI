"""Schemas for provenance-aware historical market observations."""
from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class MarketQuoteCreate(BaseModel):
    asset_id: int = Field(gt=0)
    data_source_id: int = Field(gt=0)
    reference_date: date
    value: Decimal = Field(gt=0, max_digits=24, decimal_places=10)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    unit: str = Field(min_length=1, max_length=30)
    frequency: str = Field(min_length=1, max_length=20)
    data_status: str = "UNVERIFIED"
    external_id: str | None = Field(default=None, max_length=160)
    provider_symbol: str | None = Field(default=None, max_length=80)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("unit", "frequency", "data_status")
    @classmethod
    def normalize_codes(cls, value: str) -> str:
        value = value.strip().upper()
        if not value:
            raise ValueError("O campo não pode ficar vazio.")
        return value

    @field_validator("data_status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in {"UNVERIFIED", "VERIFIED", "ESTIMATED", "STALE"}:
            raise ValueError("Status de dado inválido.")
        return value


class MarketQuoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    asset_id: int
    data_source_id: int
    reference_date: date
    value: Decimal
    currency: str
    unit: str
    frequency: str
    data_status: str
    external_id: str | None
    provider_symbol: str | None
    collected_at: datetime
    created_at: datetime


class MarketQuoteListResponse(BaseModel):
    items: list[MarketQuoteRead]
    total: int
