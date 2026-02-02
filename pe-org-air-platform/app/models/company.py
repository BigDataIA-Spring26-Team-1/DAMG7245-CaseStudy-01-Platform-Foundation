from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    ticker: Optional[str] = Field(default=None, max_length=10)
    industry_id: Optional[str] = Field(default=None, max_length=36)
    position_factor: float = Field(default=0.0, ge=-1.0, le=1.0)
    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str | None):
        if v is None:
            return v
        if not v.isupper():
            raise ValueError("ticker must be uppercase")
        return v


class CompanyUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    ticker: Optional[str] = Field(default=None, max_length=10)
    industry_id: Optional[str] = Field(default=None, max_length=36)
    position_factor: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str | None):
        if v is None:
            return v
        if not v.isupper():
            raise ValueError("ticker must be uppercase")
        return v


class CompanyOut(BaseModel):
    id: str
    name: str
    ticker: Optional[str]
    industry_id: Optional[str]
    position_factor: float
    is_deleted: bool
    created_at: datetime
    updated_at: Optional[datetime]
