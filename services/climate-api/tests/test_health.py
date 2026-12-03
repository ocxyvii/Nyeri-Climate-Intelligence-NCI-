from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_only_implemented_capabilities() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "nci-climate-api"
    # Capability strings must name something the service actually serves.
    # Stage 06 adds reads of stored hazard, drought, agriculture, forecast,
    # model and alert records plus one operator-gated alert transition route;
    # no endpoint starts a job or computes an assessment in a request.
    assert body["capabilities"] == [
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
    ]
    assert all("climate" not in capability for capability in body["capabilities"])
    assert "database_configured" in body


def test_request_id_and_metrics_are_present_without_connection_strings() -> None:
    health = client.get("/health")
    assert health.headers.get("x-request-id")

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "nci_http_requests_total" in metrics.text
    assert "postgresql://" not in metrics.text
    assert "password" not in metrics.text.lower()
