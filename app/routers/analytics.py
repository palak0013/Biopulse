from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import ClickEvent, Link, User
from app.schemas import (
    LinkAnalyticsItem,
    SourceBreakdownItem,
    UserAnalyticsResponse,
)
from app.services import get_link_status

router = APIRouter(tags=["Analytics"])


@router.get("/users/{handle}/analytics", response_model=UserAnalyticsResponse)
def get_user_analytics(handle: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user),):
    user = db.query(User).filter(User.handle == handle.lower()).first()
    if current_user.handle != handle.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view analytics for your own profile.",
        )
    user = current_user

    now = datetime.now(timezone.utc)
    cutoff_24h = now - timedelta(hours=24)

    # 1. LEFT JOIN links -> click_events with conditional 24h aggregation
    link_rows = (
        db.query(
            Link,
            func.count(ClickEvent.id).label("total_clicks"),
            func.coalesce(
                func.sum(
                    case((ClickEvent.clicked_at >= cutoff_24h, 1), else_=0)
                ),
                0,
            ).label("last_24h_clicks"),
        )
        .outerjoin(ClickEvent, ClickEvent.link_id == Link.id)
        .filter(Link.user_id == user.id)
        .group_by(Link.id)
        .order_by(func.count(ClickEvent.id).desc(), Link.created_at.desc())
        .all()
    )

    links_breakdown: list[LinkAnalyticsItem] = []
    active_count = 0
    overall_clicks = 0

    for link_obj, total_clicks, last_24h_clicks in link_rows:
        computed_status = get_link_status(link_obj, now)
        if computed_status == "active":
            active_count += 1
        overall_clicks += int(total_clicks)

        links_breakdown.append(
            LinkAnalyticsItem(
                link_id=link_obj.id,
                slug=link_obj.slug,
                title=link_obj.title,
                status=computed_status,
                total_clicks=int(total_clicks),
                last_24h_clicks=int(last_24h_clicks),
            )
        )

    # 2. INNER JOIN click_events -> links to aggregate clicks by source_tag
    source_rows = (
        db.query(
            func.coalesce(ClickEvent.source_tag, "direct").label("source_tag"),
            func.count(ClickEvent.id).label("clicks"),
        )
        .join(Link, Link.id == ClickEvent.link_id)
        .filter(Link.user_id == user.id)
        .group_by(func.coalesce(ClickEvent.source_tag, "direct"))
        .order_by(func.count(ClickEvent.id).desc())
        .all()
    )

    sources_breakdown = [
        SourceBreakdownItem(source_tag=row.source_tag, clicks=int(row.clicks))
        for row in source_rows
    ]

    return UserAnalyticsResponse(
        handle=user.handle,
        total_links=len(links_breakdown),
        active_links=active_count,
        total_clicks=overall_clicks,
        links_breakdown=links_breakdown,
        sources_breakdown=sources_breakdown,
    )
