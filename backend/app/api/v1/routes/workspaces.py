import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_workspace_access
from app.core.database import get_db
from app.models.workspace import Workspace
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdateWeights,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Create a new tenant workspace with default or custom scoring weights."""
    workspace = Workspace(
        name=payload.name,
        scoring_weights=payload.scoring_weights or {"reach": 0.4, "severity": 0.4, "effort": 0.2},
    )
    db.add(workspace)
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceResponse.model_validate(workspace)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace: Workspace = Depends(verify_workspace_access),
) -> WorkspaceResponse:
    """Retrieve details for an authenticated workspace."""
    return WorkspaceResponse.model_validate(workspace)


@router.patch("/{workspace_id}/weights", response_model=WorkspaceResponse)
async def update_workspace_weights(
    payload: WorkspaceUpdateWeights,
    workspace: Workspace = Depends(verify_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Update strategic prioritization weights."""
    workspace.scoring_weights = payload.scoring_weights
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceResponse.model_validate(workspace)
