from __future__ import annotations    
import redis
from app.config import settings
import json
import os
from typing import Any, Optional


 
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
    

def get_redis_client() -> redis.Redis:
    host = os.getenv("REDIS_HOST", "localhost")
    port = int(os.getenv("REDIS_PORT", "6379"))
    db = int(os.getenv("REDIS_DB", "0"))
    # decode_responses=True makes values come back as str (easier for JSON)
    return redis.Redis(host=host, port=port, db=db, decode_responses=True)


def redis_ping() -> tuple[bool, str]:
    try:
        r = get_redis_client()
        return (r.ping() is True, "ok")
    except Exception as e:
        return (False, str(e))


def cache_get_json(key: str) -> Optional[dict[str, Any]]:
    r = get_redis_client()
    val = r.get(key)
    if not val:
        return None
    return json.loads(val)


def cache_set_json(key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
    r = get_redis_client()
    r.setex(key, ttl_seconds, json.dumps(payload, default=str))


def cache_delete(key: str) -> None:
    r = get_redis_client()
    r.delete(key)
