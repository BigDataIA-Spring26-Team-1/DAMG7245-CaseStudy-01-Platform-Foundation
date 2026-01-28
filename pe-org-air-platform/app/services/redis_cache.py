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