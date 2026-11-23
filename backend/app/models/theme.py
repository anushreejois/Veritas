import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Theme(Base):
    __tablename__ = "themes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    unique_user_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_mentions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_impact_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pm_impact_override: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    effort_estimate: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    conflict_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    conflict_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_loud_user_skewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    workspace = relationship("Workspace", back_populates="themes")
    evidence_links = relationship(
        "ThemeEvidence",
        back_populates="theme",
        cascade="all, delete-orphan",
    )
    prds = relationship(
        "PRD",
        back_populates="theme",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_themes_tenant", "workspace_id", "created_at"),
    )
