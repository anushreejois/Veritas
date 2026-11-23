import uuid
from datetime import datetime
from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scoring_weights: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {"reach": 0.4, "severity": 0.4, "effort": 0.2},
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    feedback_items = relationship(
        "FeedbackItem",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    analytics_metrics = relationship(
        "AnalyticsMetric",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    themes = relationship(
        "Theme",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    prds = relationship(
        "PRD",
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
