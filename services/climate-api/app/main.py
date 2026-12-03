"""NCI computation service.

Stage 01 established the service boundary. Stage 02 added ingestion and
acquisition tooling. Stage 03 adds the geospatial read API: administrative
boundaries, hierarchy, point lookup, layer and raster metadata, and published
zonal statistics.

Deliberately absent: arbitrary spatial query execution, raster upload endpoints
and any endpoint that computes zonal statistics inside a request.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse

from nci_admin.api import router as admin_router
from nci_analytics.api import router as analytics_router
from nci_db import close_all, health as database_health, open_pool, pool_stats
from nci_forecast.api import (
    alert_router,
    forecast_router,
    notification_router,
    official_router,
    warning_router,
)
from nci_geo.api import router as geo_router
from nci_insights.api import router as insights_router
from nci_live.api import router as live_router
from nci_process.api import router as processing_router
from nci_risk.api import router as risk_router
from nci_verify.api import router as verification_router

from .config import settings
from .observability import ObservabilityMiddleware, metrics_text

logger = logging.getLogger("nci.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Open the bounded database pool once, close it once.

    A missing or unreachable database does not crash the process: `/health`
    still answers and `/health/database` reports the reason. In production a
    missing ``NCI_DATABASE_URL`` is a configuration error, logged without a
    value, because every data route would otherwise return 503.
    """
    for error in settings.configuration_errors():
        logger.error("configuration error: %s", error)
    if settings.database_url:
        try:
            open_pool(settings.database_url)
            report = database_health(settings.database_url)
            if report["connected"]:
                logger.info(
                    "database connected host=%s port=%s database=%s postgis=%s",
                    report["target"]["host"],
                    report["target"]["port"],
                    report["target"]["database"],
                    report.get("postgis", {}).get("version") or "not installed",
                )
            else:
                logger.error("database unavailable: %s", report.get("error", "unknown error"))
        except Exception as exc:  # configuration errors already name the variable
            logger.error("database pool could not start: %s", type(exc).__name__)
    else:
        logger.warning("NCI_DATABASE_URL is not set; data endpoints will return 503.")

    yield
    close_all()


app = FastAPI(
    title="NCI Climate API",
    version=settings.version,
    description=(
        "Scientific and geospatial computation service for Nyeri Climate Intelligence. "
        "Serves validated administrative geography and published layer metadata; "
        "no climate product is served before its data and method are approved."
    ),
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(ObservabilityMiddleware)

app.include_router(geo_router)
app.include_router(processing_router)
app.include_router(analytics_router)
app.include_router(risk_router)
app.include_router(live_router)
app.include_router(insights_router)
app.include_router(forecast_router)
app.include_router(warning_router)
app.include_router(alert_router)
app.include_router(notification_router)
app.include_router(official_router)
app.include_router(admin_router)
app.include_router(verification_router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, object]:
    """Report service identity and the capabilities actually implemented."""
    return {
        "status": "ok",
        "service": "nci-climate-api",
        "version": settings.version,
        "environment": settings.environment,
        "capabilities": [
            "geospatial:administrative_boundaries",
            "geospatial:hierarchy",
            "geospatial:point_lookup",
            "geospatial:layer_metadata",
            "geospatial:raster_metadata",
            "geospatial:zonal_statistics_read",
            "processing:variable_dictionary",
            "processing:availability",
            "processing:run_history",
            "processing:products_read",
            "processing:quality_reports_read",
            "analytics:indicator_registry",
            "analytics:baselines",
            "analytics:series_read",
            "analytics:anomalies_read",
            "analytics:trends_read",
            "analytics:spi_read",
            "analytics:completeness_read",
            "analytics:freshness_read",
            "analytics:provenance_read",
            "risk:hazard_registry",
            "risk:exposure_registry",
            "risk:vulnerability_registry",
            "risk:hazard_assessments_read",
            "risk:drought_monitoring_read",
            "risk:extreme_events_read",
            "risk:agriculture_monitoring_read",
            "risk:forecast_sources_read",
            "risk:projections_read",
            "risk:model_registry",
            "risk:predictions_read",
            "risk:alerts_read",
            "risk:alert_review_workflow",
            "risk:freshness_read",
            "live:provider_health",
            "live:forecast_read",
            "live:observations_read",
            "live:locations",
            "insights:feed_read",
            "insights:coverage_read",
            "forecast:models_read",
            "forecast:comparison_read",
            "warnings:signals_read",
            "warnings:verification_read",
            "alerts:centre_read",
            "notifications:preferences_write",
            "official_warnings:read",
            "admin:provider_management",
            "admin:synchronisation_control",
            "admin:operations_health",
            "verification:quality_checks",
            "verification:cross_source_reports",
            "verification:coverage",
            "verification:alert_review",
            "verification:model_monitoring",
            "verification:improvement_register",
        ],
        "database_configured": bool(settings.database_url),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/metrics", tags=["system"], response_class=PlainTextResponse)
def metrics() -> PlainTextResponse:
    """Per-process Prometheus metrics. No labels contain user data or secrets."""
    body = metrics_text()
    try:
        stats = pool_stats(settings.database_url or None)
        body += "# HELP nci_db_pool_size Current pooled database connections.\n"
        body += "# TYPE nci_db_pool_size gauge\n"
        body += f"nci_db_pool_size {stats.get('size') if stats.get('available') else 0}\n"
        body += "# HELP nci_db_pool_idle Idle pooled database connections.\n"
        body += "# TYPE nci_db_pool_idle gauge\n"
        body += f"nci_db_pool_idle {stats.get('idle') if stats.get('available') else 0}\n"
    except Exception:
        pass
    return PlainTextResponse(body, media_type="text/plain; version=0.0.4")


@app.get("/health/database", tags=["system"])
def database_healthcheck() -> JSONResponse:
    """Live PostgreSQL/PostGIS readiness probe.

    Returns 200 only when a pooled connection succeeded and PostGIS is
    installed. The body names the host, port, database and connection role but
    never the password or DSN. Set ``NCI_DATABASE_URL`` to enable it.
    """
    report = database_health(settings.database_url or None)
    status_code = 200 if report.get("status") == "ok" else 503
    return JSONResponse(
        status_code=status_code,
        content=report,
        headers={"cache-control": "no-store"},
    )
