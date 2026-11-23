from fastapi import APIRouter
from app.api.v1.routes import analytics, feedback, health, prds, themes, workspaces

api_v1_router = APIRouter(prefix="/api/v1")

# Include sub-routers adhering to version-first convention
api_v1_router.include_router(health.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(feedback.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(themes.router)
api_v1_router.include_router(prds.router)
