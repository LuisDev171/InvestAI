"""FastAPI application entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.metrics import router as metrics_router
from app.core.config import get_settings
from app.core.lifespan import application_lifespan
from app.core.observability import ObservabilityMiddleware
from app.modules.assets.routes import router as assets_router
from app.modules.data_sources.routes import router as data_sources_router
from app.modules.market_data.routes import router as market_data_router
from app.modules.portfolios.routes import router as portfolios_router

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0", debug=settings.app_debug,
              description="API da plataforma InvestAI para análise e simulação financeira.",
              lifespan=application_lifespan)
app.add_middleware(ObservabilityMiddleware)
# Credentialed requests are restricted to the explicit origin allowlist; never use "*".
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list(),
                   allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
                   expose_headers=["X-Request-ID"], max_age=600)
app.include_router(health_router)
app.include_router(metrics_router)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(assets_router, prefix=settings.api_v1_prefix)
app.include_router(data_sources_router, prefix=settings.api_v1_prefix)
app.include_router(market_data_router, prefix=settings.api_v1_prefix)
app.include_router(portfolios_router, prefix=settings.api_v1_prefix)
