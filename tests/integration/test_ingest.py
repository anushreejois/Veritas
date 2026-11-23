import os
import sys
from pathlib import Path

# Add backend directory to path
backend_path = Path(__file__).resolve().parent.parent.parent / "backend"
sys.path.insert(0, str(backend_path))

import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.anyio
async def test_health_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database_connected"] is True


@pytest.mark.anyio
async def test_create_and_get_workspace():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        create_res = await ac.post(
            "/api/v1/workspaces",
            json={"name": "Test Integration Workspace"},
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert "id" in created
        workspace_id = created["id"]

        get_res = await ac.get(f"/api/v1/workspaces/{workspace_id}")
        assert get_res.status_code == 200
        assert get_res.json()["name"] == "Test Integration Workspace"


@pytest.mark.anyio
async def test_feedback_ingest_json_with_pii_and_noise():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Create workspace first
        ws_res = await ac.post("/api/v1/workspaces", json={"name": "JSON Ingest Workspace"})
        workspace_id = ws_res.json()["id"]

        # Ingest items containing PII, noise, and duplicates
        payload = {
            "items": [
                {
                    "source_type": "zendesk",
                    "user_identifier": "test_user_1@corp.com",
                    "raw_text": "Export to CSV crashes when exporting 20000 transactions with 504 error.",
                    "sentiment_severity": 4.5,
                },
                {
                    "source_type": "zendesk",
                    "user_identifier": "test_user_2@corp.com",
                    "raw_text": "Please email me at sensitive.user@company.com about table latency.",
                    "sentiment_severity": 3.0,
                },
                {
                    "source_type": "zendesk",
                    "user_identifier": "spammer@junk.com",
                    "raw_text": "pls fix",  # Noise (<4 words)
                    "sentiment_severity": 1.0,
                },
                {
                    "source_type": "zendesk",
                    "user_identifier": "test_user_1@corp.com",
                    "raw_text": "Export to CSV crashes when exporting 20000 transactions with 504 error.",  # Exact duplicate
                    "sentiment_severity": 4.5,
                },
            ]
        }

        res = await ac.post(f"/api/v1/workspaces/{workspace_id}/feedback-ingest", json=payload)
        assert res.status_code == 202
        receipt = res.json()

        assert receipt["total_received"] == 4
        assert receipt["inserted_count"] == 2
        assert receipt["noise_filtered_count"] == 1
        assert receipt["deduplicated_count"] == 1
        assert receipt["pii_redacted_count"] == 1


@pytest.mark.anyio
async def test_feedback_ingest_csv_fixture():
    csv_path = Path(__file__).resolve().parent.parent / "fixtures" / "feedback.csv"
    assert csv_path.exists(), "feedback.csv fixture not found"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        ws_res = await ac.post("/api/v1/workspaces", json={"name": "CSV Ingest Workspace"})
        workspace_id = ws_res.json()["id"]

        with open(csv_path, "rb") as f:
            files = {"file": ("feedback.csv", f, "text/csv")}
            res = await ac.post(f"/api/v1/workspaces/{workspace_id}/feedback-ingest", files=files)

        assert res.status_code == 202
        receipt = res.json()
        assert receipt["total_received"] > 0
        assert receipt["inserted_count"] > 0
        assert receipt["noise_filtered_count"] >= 2  # 'pls fix', 'broken app'
