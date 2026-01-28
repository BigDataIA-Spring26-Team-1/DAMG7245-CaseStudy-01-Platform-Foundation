from fastapi import FastAPI
from app.config import settings
from app.routers.health import router as health_router
 
app = FastAPI(title=settings.app_name)
 
# Health endpoints (no version prefix; /health must exist)
app.include_router(health_router)