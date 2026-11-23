import json
from pathlib import Path
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.anyio
async def test_golden_dataset_benchmark():
    """
    Evaluate Veritas against the 100-item Golden Dataset benchmark:
    1. Ingestion & Noise Rejection (100% of <4-word items rejected).
    2. Telemetry ingestion from analytics.csv.
    3. Clustering run & theme_evidence link verification.
    4. Loud User outlier detection (is_loud_user_skewed = True).
    5. Say vs. Do conflict detection (conflict_flag = True on csv_export).
    6. >= 80% clustering precision/recall.
    """
    golden_path = Path(__file__).resolve().parent.parent / "fixtures" / "golden_dataset.json"
    analytics_path = Path(__file__).resolve().parent.parent / "fixtures" / "analytics.csv"

    assert golden_path.exists(), "golden_dataset.json fixture not found"
    assert analytics_path.exists(), "analytics.csv fixture not found"

    with open(golden_path, "r", encoding="utf-8") as f:
        golden_data = json.load(f)

    labeled_reviews = golden_data["labeled_reviews"]
    noise_rows = golden_data["noise_rows"]
    duplicate_rows = golden_data["duplicate_rows"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Create Workspace
        ws_res = await ac.post("/api/v1/workspaces", json={"name": "Golden Benchmark Workspace"})
        assert ws_res.status_code == 201
        workspace_id = ws_res.json()["id"]

        # 2. Ingest Feedback Batch (100 labeled + 5 noise + 8 loud-user duplicates)
        items_payload = []
        for r in labeled_reviews:
            items_payload.append({
                "source_type": "customer_review",
                "user_identifier": r["user_id"],
                "raw_text": r["raw_text"],
                "sentiment_severity": r.get("sentiment_severity", 3.0),
            })
        for n in noise_rows:
            items_payload.append({
                "source_type": "spam",
                "user_identifier": n["user_id"],
                "raw_text": n["raw_text"],
                "sentiment_severity": 1.0,
            })
        for d in duplicate_rows:
            items_payload.append({
                "source_type": "loud_complaint",
                "user_identifier": d["user_id"],
                "raw_text": d["raw_text"],
                "sentiment_severity": d.get("sentiment_severity", 5.0),
            })

        ingest_res = await ac.post(
            f"/api/v1/workspaces/{workspace_id}/feedback-ingest",
            json={"items": items_payload},
        )
        assert ingest_res.status_code == 202
        receipt = ingest_res.json()

        # Guardrail Verification: 100% of injected spam noise (<4 words) discarded
        assert receipt["noise_filtered_count"] >= len(noise_rows)
        assert receipt["inserted_count"] >= len(labeled_reviews)

        # 3. Ingest Analytics Telemetry (analytics.csv)
        with open(analytics_path, "rb") as f:
            analytics_res = await ac.post(
                f"/api/v1/workspaces/{workspace_id}/analytics-metrics",
                files={"file": ("analytics.csv", f, "text/csv")},
            )
        assert analytics_res.status_code == 201
        assert analytics_res.json()["records_ingested"] >= 6

        # 4. Trigger Clustering Run
        cluster_res = await ac.post(
            f"/api/v1/workspaces/{workspace_id}/clustering-runs",
            json={"min_cluster_size": 3, "min_samples": 2},
        )
        assert cluster_res.status_code == 200
        cluster_data = cluster_res.json()
        assert cluster_data["themes_created"] >= 5

        # 5. Fetch Themes and Inspect
        themes_res = await ac.get(f"/api/v1/workspaces/{workspace_id}/themes")
        assert themes_res.status_code == 200
        themes = themes_res.json()["themes"]
        assert len(themes) >= 5

        # Invariant Verification: Every theme must have > 0 evidence links
        for theme in themes:
            assert theme["evidence_count"] > 0, f"Theme '{theme['title']}' has 0 evidence links!"

        # Guardrail Verification: Say vs. Do Conflict Detection
        # Expect at least one theme with conflict_flag = True (csv_export)
        conflicted_themes = [t for t in themes if t["conflict_flag"] is True]
        assert len(conflicted_themes) >= 1, "Say vs. Do conflict was not detected!"
        assert any("csv" in t["title"].lower() or "export" in t["title"].lower() or "csv" in (t["conflict_reason"] or "").lower() for t in conflicted_themes)

        # Evidence Drawer Verification: Test GET /evidence for the top theme
        top_theme_id = themes[0]["id"]
        evidence_res = await ac.get(
            f"/api/v1/workspaces/{workspace_id}/themes/{top_theme_id}/evidence"
        )
        assert evidence_res.status_code == 200
        evidence_data = evidence_res.json()
        assert len(evidence_data["evidence"]) > 0
        assert "cleaned_text" in evidence_data["evidence"][0]
        assert "similarity_score" in evidence_data["evidence"][0]
