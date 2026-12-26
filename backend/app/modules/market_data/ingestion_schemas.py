"""Request and response contracts for controlled data ingestion."""
from datetime import date
from pydantic import BaseModel, Field, model_validator


class MockIngestionRequest(BaseModel):
    asset_id: int = Field(gt=0)
    data_source_id: int = Field(gt=0)
    symbol: str = Field(min_length=1, max_length=80)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_range(self):
        if self.start_date > self.end_date:
            raise ValueError("A data inicial não pode ser posterior à data final.")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("O intervalo máximo permitido é de 366 dias.")
        return self


class IngestionIssueRead(BaseModel):
    code: str
    message: str
    reference_date: str | None = None


class MockIngestionResponse(BaseModel):
    provider: str
    asset_id: int
    data_source_id: int
    received: int
    inserted: int
    duplicates: int
    rejected: int
    stale: int
    issues: list[IngestionIssueRead]
