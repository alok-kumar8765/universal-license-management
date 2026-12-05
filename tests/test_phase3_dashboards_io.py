from fastapi.testclient import TestClient
from app.config import settings
from app.main import app

client = TestClient(app)


def _dev_headers() -> dict:
    login = client.post(
        "/auth/login",
        json={"email": settings.DEFAULT_DEV_EMAIL, "password": settings.DEFAULT_DEV_PASSWORD},
    )
    assert login.status_code == 200
    created = client.post("/auth/api-keys", json={"name": "Phase3 Key"})
    assert created.status_code == 201
    return {"X-API-Key": created.json()["api_key"]}


def test_analytics_chart_and_csv_json_io():
    headers = _dev_headers()
    gen = client.post(
        "/api/v1/licenses/generate",
        headers=headers,
        json={
            "product_slug": "analytics-app",
            "plan_days": 90,
            "client_email": "buyer@example.com",
            "region": "IN-KA",
            "max_devices": 2,
        },
    )
    assert gen.status_code == 201

    summary = client.get("/api/v1/analytics/summary?region=IN-KA", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_licenses"] >= 1
    assert summary.json()["region_distribution"].get("IN-KA", 0) >= 1

    png = client.get("/api/v1/analytics/chart.png", headers=headers)
    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")

    csv_export = client.get("/api/v1/analytics/export?format=csv", headers=headers)
    assert csv_export.status_code == 200
    assert "analytics-app" in csv_export.text

    json_export = client.get("/api/v1/analytics/export?format=json", headers=headers)
    assert json_export.status_code == 200
    assert "analytics-app" in json_export.text

    csv_payload = "product_slug,plan_days,client_email,region,max_devices\nimported-app,180,imp@example.com,US-CA,1\n"
    imp = client.post(
        "/api/v1/analytics/import",
        headers=headers,
        files={"file": ("licenses.csv", csv_payload.encode("utf-8"), "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1