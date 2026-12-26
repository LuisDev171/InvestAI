"""Pydantic schemas for asset catalog requests and responses."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AssetCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=180)
    asset_class: str = Field(min_length=1, max_length=60)
    market: str = Field(default="BR", min_length=1, max_length=60)
    currency: str = Field(default="BRL", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    source_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("ticker", "asset_class", "market", "currency")
    @classmethod
    def normalize_codes(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("O código não pode ficar vazio.")
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("O nome não pode ficar vazio.")
        return normalized

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class AssetUpdate(BaseModel):
    ticker: str | None = Field(default=None, min_length=1, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=180)
    asset_class: str | None = Field(default=None, min_length=1, max_length=60)
    market: str | None = Field(default=None, min_length=1, max_length=60)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    source_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("ticker", "asset_class", "market", "currency")
    @classmethod
    def normalize_codes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("O código não pode ficar vazio.")
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("O nome não pode ficar vazio.")
        return normalized

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "AssetUpdate":
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualização.")
        nullable_fields = {"ticker", "name", "asset_class", "market", "currency"}
        null_fields = [field for field in nullable_fields if field in self.model_fields_set and getattr(self, field) is None]
        if null_fields:
            raise ValueError("Os campos de identificação não podem ser nulos.")
        return self


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticker: str
    name: str
    asset_class: str
    market: str
    currency: str
    source_id: int | None
    description: str | None
    is_active: bool
    created_at: datetime


class AssetListResponse(BaseModel):
    items: list[AssetRead]
    total: int
    limit: int
    offset: int
