import csv
import io
import logging
import uuid
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import AnalyticsMetric
from app.models.theme import Theme
from app.schemas.analytics import AnalyticsMetricInput

logger = logging.getLogger(__name__)


async def ingest_analytics_metrics(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    metrics: list[AnalyticsMetricInput],
) -> int:
    """Persist a batch of quantitative analytics telemetry records."""
    records = [
        AnalyticsMetric(
            workspace_id=workspace_id,
            feature_tag=m.feature_tag.strip().lower(),
            active_users=m.active_users,
            usage_trend_pct=m.usage_trend_pct,
        )
        for m in metrics
    ]
    session.add_all(records)
    await session.commit()
    return len(records)


def parse_analytics_csv(content: bytes) -> list[AnalyticsMetricInput]:
    """Parse multipart CSV into list of AnalyticsMetricInput objects."""
    decoded = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(decoded))
    items = []
    for row in reader:
        items.append(
            AnalyticsMetricInput(
                feature_tag=row.get("feature_tag", "").strip(),
                active_users=int(row.get("active_users", 0)),
                usage_trend_pct=float(row.get("usage_trend_pct", 0.0)),
            )
        )
    return items


async def evaluate_say_vs_do_conflicts(
    session: AsyncSession,
    workspace_id: uuid.UUID,
) -> int:
    """
    Cross-reference active workspace themes against quantitative analytics telemetry:
    1. If a theme's topic matches a feature tag where usage trend < -10.0%, set conflict_flag = True.
    2. If a theme has high complaints (>15) but active telemetry is near-zero (<10 users), set conflict_flag = True.
    """
    # Fetch themes
    themes_query = await session.execute(
        select(Theme).where(Theme.workspace_id == workspace_id)
    )
    themes = list(themes_query.scalars().all())

    # Fetch metrics
    metrics_query = await session.execute(
        select(AnalyticsMetric).where(AnalyticsMetric.workspace_id == workspace_id)
    )
    metrics = list(metrics_query.scalars().all())

    if not themes or not metrics:
        return 0

    conflicts_detected = 0

    for theme in themes:
        theme_text = f"{theme.title} {theme.summary}".lower()

        # Find best matching telemetry metric
        matched_metric: Optional[AnalyticsMetric] = None
        for m in metrics:
            tag_tokens = m.feature_tag.replace("_", " ").split()
            # If all tokens of the feature tag appear in theme text
            if all(token in theme_text for token in tag_tokens):
                matched_metric = m
                break

        if matched_metric is not None:
            # Condition A: Negative usage trend below -10%
            if matched_metric.usage_trend_pct < -10.0:
                theme.conflict_flag = True
                theme.conflict_reason = (
                    f"Vocal complaints ({theme.total_mentions} mentions) diverge from telemetry: "
                    f"actual usage of '{matched_metric.feature_tag}' dropped by {abs(matched_metric.usage_trend_pct):.1f}%."
                )
                conflicts_detected += 1
            # Condition B: High complaint volume on near-zero active adoption
            elif matched_metric.active_users < 10 and theme.total_mentions > 15:
                theme.conflict_flag = True
                theme.conflict_reason = (
                    f"High complaint volume ({theme.total_mentions} mentions) but near-zero active "
                    f"telemetry ({matched_metric.active_users} active users) on '{matched_metric.feature_tag}'."
                )
                conflicts_detected += 1

    await session.commit()
    return conflicts_detected
