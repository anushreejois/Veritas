import os
import sys
from pathlib import Path
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

# Add backend directory to path
backend_path = Path(__file__).resolve().parent.parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from app.main import app
from app.models.theme import Theme
from app.models.workspace import Workspace
from app.core.database import AsyncSessionLocal


@pytest.mark.anyio
async def test_generate_and_verify_prd_end_to_end():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Create Workspace
        ws_res = await ac.post(
            "/api/v1/workspaces",
            json={"name": "PRD Integration Workspace"},
        )
        assert ws_res.status_code == 201
        workspace_id = ws_res.json()["id"]

        # 2. Ingest feedback items
        feedback_payload = {
            "items": [
                {
                    "source_type": "zendesk",
                    "user_identifier": "alice@corp.com",
                    "raw_text": "Export to CSV crashes when exporting 20,000 transactions with 504 gateway timeout.",
                    "sentiment_severity": 4.5,
                },
                {
                    "source_type": "intercom",
                    "user_identifier": "bob@corp.com",
                    "raw_text": "CSV downloads fail for large accounts exceeding 10k rows. Please add pagination or async export.",
                    "sentiment_severity": 4.0,
                },
                {
                    "source_type": "email",
                    "user_identifier": "charlie@corp.com",
                    "raw_text": "Cannot download my weekly audit transactions report as CSV due to timeout.",
                    "sentiment_severity": 3.8,
                },
            ]
        }
        ingest_res = await ac.post(
            f"/api/v1/workspaces/{workspace_id}/feedback-ingest",
            json=feedback_payload,
        )
        assert ingest_res.status_code == 202

        # 3. Trigger clustering to form a theme and theme_evidence
        cluster_res = await ac.post(
            f"/api/v1/workspaces/{workspace_id}/clustering-runs",
            json={"min_cluster_size": 2, "min_samples": 2},
        )
        assert cluster_res.status_code == 200

        # 4. Fetch generated themes
        themes_res = await ac.get(f"/api/v1/workspaces/{workspace_id}/themes")
        assert themes_res.status_code == 200
        themes = themes_res.json()["themes"]
        assert len(themes) >= 1
        target_theme = themes[0]
        theme_id = target_theme["id"]

        # 5. Fetch theme evidence to obtain the valid whitelist of IDs
        evidence_res = await ac.get(
            f"/api/v1/workspaces/{workspace_id}/themes/{theme_id}/evidence"
        )
        assert evidence_res.status_code == 200
        evidence_items = evidence_res.json()["evidence"]
        assert len(evidence_items) >= 1
        valid_evidence_ids = {e["feedback_item_id"] for e in evidence_items}

        # 6. Generate and verify PRD
        prd_res = await ac.post(
            f"/api/v1/workspaces/{workspace_id}/themes/{theme_id}/prds",
            json={"focus_areas": ["Asynchronous export queue", "Stream compression"]},
        )
        assert prd_res.status_code == 201
        prd_data = prd_res.json()

        assert prd_data["workspace_id"] == workspace_id
        assert prd_data["theme_id"] == theme_id
        assert prd_data["verification_status"] == "verified"
        assert prd_data["cited_evidence_count"] >= 1
        assert "content_json" in prd_data

        content = prd_data["content_json"]
        assert "problem_statement" in content
        assert "requirements" in content
        assert len(content["requirements"]) >= 1

        # 7. Check 100% citation integrity: Every single cited UUID must be in valid_evidence_ids
        for req in content["requirements"]:
            assert len(req["cited_feedback_ids"]) >= 1
            for cid in req["cited_feedback_ids"]:
                assert cid in valid_evidence_ids, (
                    f"Requirement {req['id']} cited {cid} which is NOT in valid evidence {valid_evidence_ids}"
                )

        # 8. Test GET /prds/{prd_id}
        prd_id = prd_data["id"]
        get_res = await ac.get(f"/api/v1/workspaces/{workspace_id}/prds/{prd_id}")
        assert get_res.status_code == 200
        assert get_res.json()["id"] == prd_id

        # 9. Test GET /themes/{theme_id}/prds
        theme_prds_res = await ac.get(
            f"/api/v1/workspaces/{workspace_id}/themes/{theme_id}/prds"
        )
        assert theme_prds_res.status_code == 200
        theme_prds = theme_prds_res.json()["prds"]
        assert any(p["id"] == prd_id for p in theme_prds)

        # 10. Test GET /prds (workspace level)
        ws_prds_res = await ac.get(f"/api/v1/workspaces/{workspace_id}/prds")
        assert ws_prds_res.status_code == 200
        assert any(p["id"] == prd_id for p in ws_prds_res.json()["prds"])

        # 11. Test Tenant Isolation: Workspace B cannot access PRD from Workspace A
        ws_b_res = await ac.post(
            "/api/v1/workspaces",
            json={"name": "Workspace B (Isolated)"},
        )
        ws_b_id = ws_b_res.json()["id"]
        leak_res = await ac.get(f"/api/v1/workspaces/{ws_b_id}/prds/{prd_id}")
        assert leak_res.status_code == 404


@pytest.mark.anyio
async def test_generate_prd_fails_on_theme_without_evidence():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Create workspace
        ws_res = await ac.post(
            "/api/v1/workspaces",
            json={"name": "Zero Evidence Workspace"},
        )
        workspace_id = ws_res.json()["id"]

        # Manually create a theme with no evidence links
        async with AsyncSessionLocal() as session:
            empty_theme = Theme(
                workspace_id=uuid.UUID(workspace_id),
                title="Ghost Theme With Zero Evidence",
                summary="Theme without any customer backing.",
            )
            session.add(empty_theme)
            await session.commit()
            await session.refresh(empty_theme)
            empty_theme_id = str(empty_theme.id)

        # Call PRD generation endpoint
        prd_res = await ac.post(
            f"/api/v1/workspaces/{workspace_id}/themes/{empty_theme_id}/prds"
        )
        # Should be rejected with 422 Unprocessable Entity
        assert prd_res.status_code == 422
        assert "zero verified evidence" in prd_res.json()["detail"].lower()
