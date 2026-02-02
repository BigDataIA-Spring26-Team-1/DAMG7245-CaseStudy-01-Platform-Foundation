from __future__ import annotations
import math
import os
from app.services.redis_cache import cache_get_json, cache_set_json
from app.services.redis_cache import cache_delete
from app.config import settings



from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query

from app.models.company import CompanyCreate, CompanyOut, CompanyUpdate
from app.services.snowflake import get_snowflake_connection
from app.models.pagination import Page

router = APIRouter(prefix="/companies")


def _row_to_company_out(row: tuple[Any, ...]) -> CompanyOut:
    # Order must match SELECT columns
    return CompanyOut(
        id=row[0],
        name=row[1],
        ticker=row[2],
        industry_id=row[3],
        position_factor=float(row[4]) if row[4] is not None else 0.0,
        is_deleted=bool(row[5]),
        created_at=row[6],
        updated_at=row[7],
    )


@router.post("", response_model=CompanyOut, status_code=201)
def create_company(payload: CompanyCreate) -> CompanyOut:
    company_id = str(uuid4())
    now = datetime.utcnow()

    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        # Optional industry existence check (recommended)
        if payload.industry_id:
            cur.execute(
                "SELECT 1 FROM industries WHERE id = %s",
                (payload.industry_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=400, detail="Invalid industry_id")

        cur.execute(
            """
            INSERT INTO companies (id, name, ticker, industry_id, position_factor, is_deleted, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, FALSE, %s, %s)
            """,
            (
                company_id,
                payload.name,
                payload.ticker,
                payload.industry_id,
                payload.position_factor,
                now,
                now,
            ),
        )

        cur.execute(
            """
            SELECT id, name, ticker, industry_id, position_factor, is_deleted, created_at, updated_at
            FROM companies
            WHERE id = %s
            """,
            (company_id,),
        )
        row = cur.fetchone()
        return _row_to_company_out(row)
    finally:
        cur.close()
        conn.close()


@router.get("", response_model=Page[CompanyOut])

def list_companies(

    page: int = Query(default=1, ge=1),

    page_size: int = Query(default=20, ge=1, le=100),

) -> Page[CompanyOut]:

    offset = (page - 1) * page_size
 
    conn = get_snowflake_connection()

    cur = conn.cursor()

    try:

        # total count

        cur.execute(

            "SELECT COUNT(*) FROM companies WHERE is_deleted = FALSE"

        )

        total = int(cur.fetchone()[0])

        total_pages = max(1, math.ceil(total / page_size)) if total else 1
 
        # page rows

        cur.execute(

            """

            SELECT id, name, ticker, industry_id, position_factor, is_deleted, created_at, updated_at

            FROM companies

            WHERE is_deleted = FALSE

            ORDER BY created_at DESC

            LIMIT %s OFFSET %s

            """,

            (page_size, offset),

        )

        rows = cur.fetchall()

        items = [_row_to_company_out(r) for r in rows]
 
        return Page[CompanyOut](

            page=page,

            page_size=page_size,

            total=total,

            total_pages=total_pages,

            items=items,

        )

    finally:

        cur.close()

        conn.close()

 


@router.get("/{company_id}", response_model=CompanyOut)
def get_company(company_id: str) -> CompanyOut:
    cache_key = f"company:{company_id}"

    # 1) Try Redis first
    cached = cache_get_json(cache_key)
    if cached is not None:
        print("CACHE HIT", cache_key)
    else:
        print("CACHE MISS", cache_key)

    # 2) Fallback to Snowflake
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT id, name, ticker, industry_id, position_factor, is_deleted, created_at, updated_at
            FROM companies
            WHERE id = %s AND is_deleted = FALSE
            """,
            (company_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Company not found")

        company = _row_to_company_out(row)

        # 3) Store in Redis with TTL
        cache_set_json(
            cache_key,
            company.model_dump(),
            settings.redis_ttl_seconds,
        )

        return company
    finally:
        cur.close()
        conn.close()




@router.put("/{company_id}", response_model=CompanyOut)
def update_company(company_id: str, payload: CompanyUpdate) -> CompanyOut:
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        # Ensure exists
        cur.execute(
            "SELECT 1 FROM companies WHERE id = %s AND is_deleted = FALSE",
            (company_id,),
        )
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Company not found")

        # Optional industry existence check
        if payload.industry_id:
            cur.execute("SELECT 1 FROM industries WHERE id = %s", (payload.industry_id,))
            if cur.fetchone() is None:
                raise HTTPException(status_code=400, detail="Invalid industry_id")

        # Build partial update dynamically
        updates = []
        params: list[Any] = []

        if payload.name is not None:
            updates.append("name = %s")
            params.append(payload.name)
        if payload.ticker is not None:
            updates.append("ticker = %s")
            params.append(payload.ticker)
        if payload.industry_id is not None:
            updates.append("industry_id = %s")
            params.append(payload.industry_id)
        if payload.position_factor is not None:
            updates.append("position_factor = %s")
            params.append(payload.position_factor)

        updates.append("updated_at = CURRENT_TIMESTAMP()")

        if len(updates) == 1:  # only updated_at
            # No actual fields provided
            pass
        else:
            sql = f"UPDATE companies SET {', '.join(updates)} WHERE id = %s"
            params.append(company_id)
            cur.execute(sql, tuple(params))

        cur.execute(
            """
            SELECT id, name, ticker, industry_id, position_factor, is_deleted, created_at, updated_at
            FROM companies
            WHERE id = %s
            """,
            (company_id,),
        )
        row = cur.fetchone()
        cache_delete(f"company:{company_id}")
        return _row_to_company_out(row)
    finally:
        cur.close()
        conn.close()


@router.delete("/{company_id}", status_code=204)
def delete_company(company_id: str) -> None:
    conn = get_snowflake_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            UPDATE companies
            SET is_deleted = TRUE, updated_at = CURRENT_TIMESTAMP()
            WHERE id = %s AND is_deleted = FALSE
            """,
            (company_id,),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Company not found")
        cache_delete(f"company:{company_id}")
        return None
    finally:
        cur.close()
        conn.close()
