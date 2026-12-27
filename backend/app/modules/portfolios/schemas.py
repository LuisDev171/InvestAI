"""Request and response contracts for virtual portfolios."""
from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class PortfolioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value: raise ValueError("O nome não pode ficar vazio.")
        return value

class PortfolioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

class PortfolioTransactionCreate(BaseModel):
    asset_id: int = Field(gt=0)
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0, max_digits=24, decimal_places=10)
    unit_price: Decimal = Field(gt=0, max_digits=24, decimal_places=10)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    idempotency_key: str = Field(min_length=16, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")
    executed_at: datetime
    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str: return value.upper()
    @field_validator("executed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("executed_at deve incluir fuso horário.")
        return value

class PortfolioTransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    portfolio_id: int
    asset_id: int
    side: str
    quantity: Decimal
    unit_price: Decimal
    currency: str
    idempotency_key: str
    executed_at: datetime
    created_at: datetime

class PositionRead(BaseModel):
    asset_id: int
    ticker: str
    asset_name: str
    quantity: Decimal
    currency: str
    net_cash_flow: Decimal

class WatchlistCreate(BaseModel):
    asset_id: int = Field(gt=0)

class WatchlistRead(BaseModel):
    id: int
    asset_id: int
    ticker: str
    asset_name: str
    asset_class: str
    currency: str
    created_at: datetime
