from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    agent,
    auth,
    autofix,
    clients,
    gsc,
    health,
    mcp,
    monitoring,
    spider,
    users,
)
from app.api.routes import settings as settings_routes
from app.core.config import get_settings


def create_app() -> FastAPI:
    app_settings = get_settings()

    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health.router, prefix="/api")
    application.include_router(auth.router, prefix="/api/v1")
    application.include_router(users.router, prefix="/api/v1")
    application.include_router(clients.router, prefix="/api/v1")
    application.include_router(settings_routes.router, prefix="/api/v1")
    application.include_router(spider.router, prefix="/api/v1")
    application.include_router(gsc.router, prefix="/api/v1")
    application.include_router(gsc.public_router, prefix="/api/v1")
    application.include_router(agent.router, prefix="/api/v1")
    application.include_router(monitoring.monitoring_router, prefix="/api/v1")
    application.include_router(monitoring.analytics_router, prefix="/api/v1")
    application.include_router(monitoring.rank_tracker_router, prefix="/api/v1")
    application.include_router(autofix.router, prefix="/api/v1")
    application.include_router(mcp.router, prefix="/api/v1")

    return application


app = create_app()
