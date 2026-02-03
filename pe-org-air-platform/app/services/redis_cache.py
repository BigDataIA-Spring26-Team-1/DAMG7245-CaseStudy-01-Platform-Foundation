from __future__ import annotations

import json
from typing import Any, Optional

import redis

from app.config import settings


def get_redis_client() -> redis.Redis:
    # decode_responses=True gives you strings instead of bytes
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


def ping_redis() -> tuple[bool, str]:
    try:
        client = get_redis_client()
        ok = client.ping()
        return (True, "ok") if ok else (False, "ping_failed")
    except Exception as e:
        return (False, f"{type(e).__name__}: {e}")


def _to_jsonable(payload: Any) -> Any:
    if hasattr(payload, "model_dump"):
        return payload.model_dump()
    return payload


def cache_get_json(key: str) -> Optional[Any]:
    r = get_redis_client()
    val = r.get(key)
    if not val:
        return None
    return json.loads(val)


def cache_set_json(key: str, payload: Any, ttl_seconds: int) -> None:
    r = get_redis_client()
    r.setex(key, ttl_seconds, json.dumps(_to_jsonable(payload), default=str))


def cache_delete(key: str) -> None:
    r = get_redis_client()
    r.delete(key)
