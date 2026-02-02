from __future__ import annotations

import math
from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.models.assessment import AssessmentCreate, AssessmentOut, AssessmentUpdate
from app.models.dimension import DimensionScoreCreate, DimensionScoreOut
from app.models.pagination import Page
from app.services.redis_cache import cache_delete, cache_get_json, cache_set_json
from app.services.snowflake import get_snowflake_connection

router = APIRouter(prefix="/assessments")


def _row_to_assessment_out(row: tuple[Any, ...]) -> AssessmentOut:
    # Order must match SELECT columns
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


@router.post("", response_model=AssessmentOut, status_code=201)
def create_assessment(payload: AssessmentCreate) -> AssessmentOut:
    assessment_id = str(uuid4())

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        # ensure company exists and not deleted
        cur.execute(
            "SELECT 1 FROM companies WHERE id = %s AND is_deleted = FALSE",
            (payload.company_id,),
        )
        if cur.fetchone() is None:
            raise HTTPException(status_code=400, detail="Invalid company_id")

        cur.execute(
            """
            INSERT INTO assessments
            (id, company_id, assessment_type, assessment_date, status,
             primary_assessor, secondary_assessor, created_at)
            VALUES (%s, %s, %s, %s, 'draft', %s, %s, CURRENT_TIMESTAMP())
            """,
            (
                assessment_id,
                payload.company_id,
                payload.assessment_type,
                payload.assessment_date,
                payload.primary_assessor,
                payload.secondary_assessor,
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

        # invalidate any company-specific list caches if you add them later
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
        cache_set_json(cache_key, assessment.model_dump(), settings.redis_ttl_seconds)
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
        total_pages = max(1, math.ceil(total / page_size)) if total else 1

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

        return Page[AssessmentOut](
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
            items=items,
        )
    finally:
        cur.close()
        conn.close()


@router.put("/{assessment_id}", response_model=AssessmentOut)
def update_assessment(assessment_id: str, payload: AssessmentUpdate) -> AssessmentOut:
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        # ensure exists
        cur.execute("SELECT 1 FROM assessments WHERE id = %s", (assessment_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        updates = []
        params: list[Any] = []

        if payload.status is not None:
            updates.append("status = %s")
            params.append(payload.status)
        if payload.primary_assessor is not None:
            updates.append("primary_assessor = %s")
            params.append(payload.primary_assessor)
        if payload.secondary_assessor is not None:
            updates.append("secondary_assessor = %s")
            params.append(payload.secondary_assessor)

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
        return _row_to_assessment_out(row)
    finally:
        cur.close()
        conn.close()


# ---------- Dimension scores under an assessment ----------

@router.get("/{assessment_id}/dimension-scores", response_model=list[DimensionScoreOut])
def list_dimension_scores(assessment_id: str) -> list[DimensionScoreOut]:
    cache_key = f"assessment_dimensions:{assessment_id}"
    cached = cache_get_json(cache_key)
    if cached is not None:
        return [DimensionScoreOut(**x) for x in cached]

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        # ensure assessment exists
        cur.execute("SELECT 1 FROM assessments WHERE id = %s", (assessment_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        cur.execute(
            """
            SELECT id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at
            FROM dimension_scores
            WHERE assessment_id = %s
            ORDER BY created_at DESC
            """,
            (assessment_id,),
        )
        rows = cur.fetchall()
        items = [_row_to_dimension_out(r) for r in rows]

        cache_set_json(cache_key, [x.model_dump() for x in items], settings.redis_ttl_seconds)
        return items
    finally:
        cur.close()
        conn.close()


@router.post("/{assessment_id}/dimension-scores", response_model=DimensionScoreOut, status_code=201)
def upsert_dimension_score(assessment_id: str, payload: DimensionScoreCreate) -> DimensionScoreOut:
    # force the assessment_id from path (client can’t spoof)
    dim_id = str(uuid4())

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        # ensure assessment exists
        cur.execute("SELECT 1 FROM assessments WHERE id = %s", (assessment_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Assessment not found")

        # MERGE to satisfy UNIQUE(assessment_id, dimension)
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
                payload.dimension,
                payload.score,
                payload.weight,
                payload.confidence,
                payload.evidence_count,
                dim_id,
            ),
        )

        cur.execute(
            """
            SELECT id, assessment_id, dimension, score, weight, confidence, evidence_count, created_at
            FROM dimension_scores
            WHERE assessment_id = %s AND dimension = %s
            """,
            (assessment_id, payload.dimension),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=500, detail="Failed to upsert dimension score")

        cache_delete(f"assessment_dimensions:{assessment_id}")
        return _row_to_dimension_out(row)
    finally:
        cur.close()
        conn.close()
