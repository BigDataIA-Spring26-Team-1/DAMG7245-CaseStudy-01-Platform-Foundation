from __future__ import annotations

import math
from typing import Any
from uuid import uuid4
from enum import Enum

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.models.assessment import (
    AssessmentCreate,
    AssessmentOut,
    AssessmentStatus,
    AssessmentStatusUpdate,
    AssessmentUpdate,
)
from app.models.dimension import (
    DEFAULT_DIMENSION_WEIGHTS,
    DimensionScoreCreate,
    DimensionScoreOut,
    DimensionScoreUpdate,
)
from app.models.pagination import Page
from app.services.redis_cache import cache_delete, cache_get_json, cache_set_json
from app.services.snowflake import get_snowflake_connection


def _enum_to_value(x: Any) -> Any:
    return x.value if isinstance(x, Enum) else x


router = APIRouter(prefix="/assessments")
DIMENSION_WEIGHTS_CACHE_KEY = "dimension_weights"


def _row_to_assessment_out(row: tuple[Any, ...]) -> AssessmentOut:
    return AssessmentOut(
        id=row[0],
        company_id=row[1],
        assessment_type=row[2],
        assessment_date=row[3],
        status=row[4],
        primary_assessor=row[5],
        secondary_assessor=row[6],
        vr_score=float(row[7]) if row[7] is not None else None,
        confidence_lower=float(row[8]) if row[8] is not None else None,
        confidence_upper=float(row[9]) if row[9] is not None else None,
        created_at=row[10],
    )


def _row_to_dimension_out(row: tuple[Any, ...]) -> DimensionScoreOut:
    return DimensionScoreOut(
        id=row[0],
        assessment_id=row[1],
        dimension=row[2],
        score=float(row[3]),
        weight=float(row[4]) if row[4] is not None else None,
        confidence=float(row[5]) if row[5] is not None else 0.8,
        evidence_count=int(row[6]) if row[6] is not None else 0,
        created_at=row[7],
    )


ALLOWED_STATUS_TRANSITIONS: dict[AssessmentStatus, set[AssessmentStatus]] = {
    AssessmentStatus.draft: {AssessmentStatus.in_progress, AssessmentStatus.submitted},
    AssessmentStatus.in_progress: {AssessmentStatus.submitted},
    AssessmentStatus.submitted: {AssessmentStatus.approved, AssessmentStatus.superseded},
    AssessmentStatus.approved: {AssessmentStatus.superseded},
    AssessmentStatus.superseded: set(),
}


def _validate_status_transition(current: AssessmentStatus, new: AssessmentStatus) -> None:
    if new == current:
        return
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise HTTPException(status_code=400, detail="Invalid status transition")


def get_dimension_weights() -> dict[str, float]:
    cached = cache_get_json(DIMENSION_WEIGHTS_CACHE_KEY)
    if cached is not None:
        return cached
    weights = {k.value: v for k, v in DEFAULT_DIMENSION_WEIGHTS.items()}
    cache_set_json(
        DIMENSION_WEIGHTS_CACHE_KEY,
        weights,
        settings.redis_ttl_dimension_weights_seconds,
    )
    return weights


@router.post("", response_model=AssessmentOut, status_code=201)
def create_assessment(payload: AssessmentCreate) -> AssessmentOut:
    assessment_id = str(uuid4())
    company_id = str(payload.company_id)

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT 1 FROM companies WHERE id = %s AND is_deleted = FALSE",
            (company_id,),
        )
        if cur.fetchone() is None:
            raise HTTPException(status_code=400, detail="Invalid company_id")

        cur.execute(
            """
            INSERT INTO assessments
            (id, company_id, assessment_type, assessment_date, status,
             primary_assessor, secondary_assessor, vr_score, confidence_lower,
             confidence_upper, created_at)
            VALUES (%s, %s, %s, %s, 'draft', %s, %s, %s, %s, %s, CURRENT_TIMESTAMP())
            """,
            (
                assessment_id,
                company_id,
                _enum_to_value(payload.assessment_type),
                payload.assessment_date,
                payload.primary_assessor,
                payload.secondary_assessor,
                payload.vr_score,
                payload.confidence_lower,
                payload.confidence_upper,
            ),
        )

        cur.execute(
            """
            SELECT id, company_id, assessment_type, assessment_date, status,
                   primary_assessor, secondary_assessor, vr_score,
                   confidence_lower, confidence_upper, created_at
            FROM assessments
            WHERE id = %s
            """,
            (assessment_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=500, detail="Failed to create assessment")

        cache_delete(f"assessment:{assessment_id}")
        cache_delete(f"assessment_dimensions:{assessment_id}")

        return _row_to_assessment_out(row)
    finally:
        cur.close()
        conn.close()


@router.get("/{assessment_id}", response_model=AssessmentOut)
def get_assessment(assessment_id: str) -> AssessmentOut:
    cache_key = f"assessment:{assessment_id}"
    cached = cache_get_json(cache_key)
    if cached is not None:
        return AssessmentOut(**cached)

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id, company_id, assessment_type, assessment_date, status,
                   primary_assessor, secondary_assessor, vr_score,
                   confidence_lower, confidence_upper, created_at
            FROM assessments
            WHERE id = %s
            """,
            (assessment_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        assessment = _row_to_assessment_out(row)
        cache_set_json(cache_key, assessment, settings.redis_ttl_assessment_seconds)
        return assessment
    finally:
        cur.close()
        conn.close()


@router.get("", response_model=Page[AssessmentOut])
def list_assessments(
    company_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[AssessmentOut]:
    offset = (page - 1) * page_size

    where = ""
    params: list[Any] = []
    if company_id:
        where = "WHERE company_id = %s"
        params.append(company_id)

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT COUNT(*) FROM assessments {where}", tuple(params))
        total = int(cur.fetchone()[0])

        cur.execute(
            f"""
            SELECT id, company_id, assessment_type, assessment_date, status,
                   primary_assessor, secondary_assessor, vr_score,
                   confidence_lower, confidence_upper, created_at
            FROM assessments
            {where}
            ORDER BY assessment_date DESC, created_at DESC
            LIMIT %s OFFSET %s
            """,
            tuple(params + [page_size, offset]),
        )
        rows = cur.fetchall()
        items = [_row_to_assessment_out(r) for r in rows]

        return Page.create(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
        )
    finally:
        cur.close()
        conn.close()


@router.put("/{assessment_id}", response_model=AssessmentOut)
def update_assessment(assessment_id: str, payload: AssessmentUpdate) -> AssessmentOut:
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT status FROM assessments WHERE id = %s", (assessment_id,))
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Assessment not found")
        current_status = AssessmentStatus(row[0])

        updates = []
        params: list[Any] = []

        if payload.status is not None:
            _validate_status_transition(current_status, payload.status)
            updates.append("status = %s")
            params.append(_enum_to_value(payload.status))
        if payload.primary_assessor is not None:
            updates.append("primary_assessor = %s")
            params.append(payload.primary_assessor)
        if payload.secondary_assessor is not None:
            updates.append("secondary_assessor = %s")
            params.append(payload.secondary_assessor)
        if payload.vr_score is not None:
            updates.append("vr_score = %s")
            params.append(payload.vr_score)
        if payload.confidence_lower is not None:
            updates.append("confidence_lower = %s")
            params.append(payload.confidence_lower)
        if payload.confidence_upper is not None:
            updates.append("confidence_upper = %s")
            params.append(payload.confidence_upper)

        if updates:
            sql = f"UPDATE assessments SET {', '.join(updates)} WHERE id = %s"
            params.append(assessment_id)
            cur.execute(sql, tuple(params))

        cur.execute(
            """
            SELECT id, company_id, assessment_type, assessment_date, status,
                   primary_assessor, secondary_assessor, vr_score,
                   confidence_lower, confidence_upper, created_at
            FROM assessments
            WHERE id = %s
            """,
            (assessment_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        cache_delete(f"assessment:{assessment_id}")
        cache_delete(f"assessment_dimensions:{assessment_id}")
        return _row_to_assessment_out(row)
    finally:
        cur.close()
        conn.close()


@router.patch("/{assessment_id}/status", response_model=AssessmentOut)
def update_assessment_status(
    assessment_id: str, payload: AssessmentStatusUpdate
) -> AssessmentOut:
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT status FROM assessments WHERE id = %s", (assessment_id,))
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Assessment not found")
        current_status = AssessmentStatus(row[0])
        _validate_status_transition(current_status, payload.status)

        cur.execute(
            "UPDATE assessments SET status = %s WHERE id = %s",
            (_enum_to_value(payload.status), assessment_id),
        )

        cur.execute(
            """
            SELECT id, company_id, assessment_type, assessment_date, status,
                   primary_assessor, secondary_assessor, vr_score,
                   confidence_lower, confidence_upper, created_at
            FROM assessments
            WHERE id = %s
            """,
            (assessment_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        cache_delete(f"assessment:{assessment_id}")
        cache_delete(f"assessment_dimensions:{assessment_id}")
        return _row_to_assessment_out(row)
    finally:
        cur.close()
        conn.close()


@router.get("/{assessment_id}/scores", response_model=Page[DimensionScoreOut])
def list_dimension_scores(
    assessment_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[DimensionScoreOut]:
    offset = (page - 1) * page_size
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM assessments WHERE id = %s", (assessment_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        cur.execute(
            "SELECT COUNT(*) FROM dimension_scores WHERE assessment_id = %s",
            (assessment_id,),
        )
        total = int(cur.fetchone()[0])

        cur.execute(
            """
            SELECT id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at
            FROM dimension_scores
            WHERE assessment_id = %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            (assessment_id, page_size, offset),
        )
        rows = cur.fetchall()
        items = [_row_to_dimension_out(r) for r in rows]

        return Page.create(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
        )
    finally:
        cur.close()
        conn.close()


@router.get("/{assessment_id}/dimension-scores", response_model=Page[DimensionScoreOut])
def list_dimension_scores_legacy(
    assessment_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[DimensionScoreOut]:
    return list_dimension_scores(assessment_id=assessment_id, page=page, page_size=page_size)


@router.post("/{assessment_id}/scores", response_model=DimensionScoreOut, status_code=201)
def upsert_dimension_score(assessment_id: str, payload: DimensionScoreCreate) -> DimensionScoreOut:
    new_id = str(uuid4())
    weights = get_dimension_weights()
    weight = payload.weight
    if weight is None:
        weight = weights[_enum_to_value(payload.dimension)]

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM assessments WHERE id = %s", (assessment_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        cur.execute(
            """
            MERGE INTO dimension_scores t
            USING (
                SELECT %s AS assessment_id,
                       %s AS dimension,
                       %s AS score,
                       %s AS weight,
                       %s AS confidence,
                       %s AS evidence_count
            ) s
            ON t.assessment_id = s.assessment_id AND t.dimension = s.dimension
            WHEN MATCHED THEN UPDATE SET
                score = s.score,
                weight = s.weight,
                confidence = s.confidence,
                evidence_count = s.evidence_count
            WHEN NOT MATCHED THEN INSERT
                (id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at)
            VALUES
                (%s, s.assessment_id, s.dimension, s.score, s.weight, s.confidence, s.evidence_count, CURRENT_TIMESTAMP())
            """,
            (
                assessment_id,
                _enum_to_value(payload.dimension),
                payload.score,
                weight,
                payload.confidence,
                payload.evidence_count,
                new_id,
            ),
        )

        cur.execute(
            """
            SELECT id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at
            FROM dimension_scores
            WHERE assessment_id = %s AND dimension = %s
            """,
            (assessment_id, _enum_to_value(payload.dimension)),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=500, detail="Failed to upsert dimension score")

        cache_delete(f"assessment:{assessment_id}")
        cache_delete(f"assessment_dimensions:{assessment_id}")
        return _row_to_dimension_out(row)
    finally:
        cur.close()
        conn.close()


@router.post("/{assessment_id}/dimension-scores", response_model=DimensionScoreOut, status_code=201)
def upsert_dimension_score_legacy(
    assessment_id: str, payload: DimensionScoreCreate
) -> DimensionScoreOut:
    return upsert_dimension_score(assessment_id=assessment_id, payload=payload)


@router.put("/scores/{score_id}", response_model=DimensionScoreOut)
def update_dimension_score(score_id: str, payload: DimensionScoreUpdate) -> DimensionScoreOut:
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at
            FROM dimension_scores
            WHERE id = %s
            """,
            (score_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Dimension score not found")

        updates = []
        params: list[Any] = []

        if payload.score is not None:
            updates.append("score = %s")
            params.append(payload.score)
        if payload.weight is not None:
            updates.append("weight = %s")
            params.append(payload.weight)
        if payload.confidence is not None:
            updates.append("confidence = %s")
            params.append(payload.confidence)
        if payload.evidence_count is not None:
            updates.append("evidence_count = %s")
            params.append(payload.evidence_count)

        if updates:
            sql = f"UPDATE dimension_scores SET {', '.join(updates)} WHERE id = %s"
            params.append(score_id)
            cur.execute(sql, tuple(params))

        cur.execute(
            """
            SELECT id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at
            FROM dimension_scores
            WHERE id = %s
            """,
            (score_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Dimension score not found")

        score = _row_to_dimension_out(row)
        cache_delete(f"assessment:{score.assessment_id}")
        cache_delete(f"assessment_dimensions:{score.assessment_id}")
        return score
    finally:
        cur.close()
        conn.close()
