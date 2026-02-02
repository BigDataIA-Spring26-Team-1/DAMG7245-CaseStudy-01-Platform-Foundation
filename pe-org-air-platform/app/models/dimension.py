from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pydantic import BaseModel, Field


class DimensionName(StrEnum):
    data_infrastructure = "data_infrastructure"
    ai_governance = "ai_governance"
    technology_stack = "technology_stack"
    talent_skills = "talent_skills"
    leadership_vision = "leadership_vision"
    use_case_portfolio = "use_case_portfolio"
    culture_change = "culture_change"


class DimensionScoreCreate(BaseModel):
    assessment_id: str
    dimension: DimensionName
    score: float = Field(ge=0, le=100)
    weight: float | None = Field(default=None, ge=0, le=1)
    confidence: float = Field(default=0.8, ge=0, le=1)
    evidence_count: int = Field(default=0, ge=0)


class DimensionScoreOut(BaseModel):
    id: str
    assessment_id: str
    dimension: DimensionName
    score: float
    weight: float | None = None
    confidence: float
    evidence_count: int
    created_at: datetime | None = None