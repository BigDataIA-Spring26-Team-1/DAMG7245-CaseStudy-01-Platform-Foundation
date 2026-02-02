from fastapi import FastAPI
from app.config import settings
from app.routers.health import router as health_router
from app.routers.companies import router as companies_router
app = FastAPI(title=settings.app_name)
 
# Health endpoints (no version prefix; /health must exist)
app.include_router(health_router)
 
# Versioned API endpoints
app.include_router(
    companies_router,
    prefix="/api/v1",
    tags=["companies"],
)