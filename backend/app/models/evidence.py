import uuid
from sqlalchemy import Float, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ThemeEvidence(Base):
    __tablename__ = "theme_evidence"

    theme_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("themes.id", ondelete="CASCADE"),
        primary_key=True,
    )
    feedback_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feedback_items.id", ondelete="CASCADE"),
        primary_key=True,
    )
    similarity_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    # Relationships
    theme = relationship("Theme", back_populates="evidence_links")
    feedback_item = relationship("FeedbackItem", back_populates="evidence_links")

    __table_args__ = (
        Index("idx_theme_evidence_feedback", "feedback_item_id"),
    )
