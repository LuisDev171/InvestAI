"""Validation schemas for data-source metadata."""
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DataSourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    provider_type: str = Field(min_length=2, max_length=60)
    base_url: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("name", "provider_type")
    @classmethod
    def normalize_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O campo não pode ficar vazio.")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        from urllib.parse import urlsplit
        value = value.strip()
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("A URL base deve usar HTTPS e não pode conter credenciais.")
        if parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1"} or parsed.hostname.lower().endswith(".local"):
            raise ValueError("Hosts locais não são permitidos.")
        return value.rstrip("/")


class DataSourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    provider_type: str | None = Field(default=None, min_length=2, max_length=60)
    base_url: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=5000)
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualização.")
        for key in ("name", "provider_type"):
            if key in self.model_fields_set and (getattr(self, key) is None or not getattr(self, key).strip()):
                raise ValueError(f"{key} não pode ser nulo ou vazio.")
        return self

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        return DataSourceCreate.validate_base_url(value)


class DataSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    provider_type: str
    base_url: str | None
    description: str | None
    is_active: bool
    created_at: datetime


class DataSourceListResponse(BaseModel):
    items: list[DataSourceRead]
    total: int
