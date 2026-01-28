from fastapi import APIRouter, status
from app.services.redis_cache import ping_redis
from app.services.snowflake import ping_snowflake
from app.services.s3_storage import ping_s3
 
router = APIRouter(tags=["health"])
 
 
@router.get("/health")
def health():
    # Minimal health: service is up
    return {"status": "ok"}
 
 
@router.get("/health/detailed")
def health_detailed():
    redis_ok, redis_msg = ping_redis()
    sf_ok, sf_msg = ping_snowflake()
    s3_ok, s3_msg = ping_s3()
 
    deps = {
        "redis": {"ok": redis_ok, "message": redis_msg},
        "snowflake": {"ok": sf_ok, "message": sf_msg},
        "s3": {"ok": s3_ok, "message": s3_msg},
    }
 
    all_ok = all(d["ok"] for d in deps.values())
    http_code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
 
    return {
        "status": "ok" if all_ok else "degraded",
        "dependencies": deps,
        "http_status": http_code,
    }