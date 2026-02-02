from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from pydantic import BaseModel, Field


class AssessmentType(StrEnum):
    screening = "screening"
    due_diligence = "due_diligence"
    quarterly = "quarterly"
    exit_prep = "exit_prep"


class AssessmentStatus(StrEnum):
    draft = "draft"
    in_progress = "in_progress"
    submitted = "submitted"
    approved = "approved"
    superseded = "superseded"


class AssessmentCreate(BaseModel):
    company_id: str
    assessment_type: AssessmentType
    assessment_date: date
    primary_assessor: str | None = None
    secondary_assessor: str | None = None


class AssessmentUpdate(BaseModel):
    status: AssessmentStatus | None = None
    primary_assessor: str | None = None
    secondary_assessor: str | None = None


class AssessmentOut(BaseModel):
    id: str
    company_id: str
    assessment_type: AssessmentType
    assessment_date: date
    status: AssessmentStatus
    primary_assessor: str | None
    secondary_assessor: str | None
    vr_score: float | None = None
    confidence_lower: float | None = None
    confidence_upper: float | None = None
    created_at: datetime | None = None
