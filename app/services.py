import hashlib
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from app.models import ClickEvent, Link


def get_link_status(link: Link, now: datetime | None = None) -> str:
    """Computes the real-time lifecycle status of a link."""
    current_time = now or datetime.now(timezone.utc)

    if not link.is_active:
        return "disabled"
    if link.starts_at and current_time < link.starts_at:
        return "scheduled"
    if link.expires_at and current_time >= link.expires_at:
        return "expired"
    return "active"


def is_link_live(link: Link, now: datetime | None = None) -> bool:
    """Returns True only if the link should be publicly visible and clickable right now."""
    return get_link_status(link, now) == "active"


def build_visitor_hash(ip_address: str, user_agent: str) -> str:
    """Creates a one-way SHA-256 fingerprint without storing raw IP addresses."""
    raw = f"{ip_address}:{user_agent}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def record_click_if_unique(
    db: Session,
    link: Link,
    src: str | None,
    ip_address: str,
    user_agent: str,
    referrer: str | None,
    dedupe_seconds: int = 5,
) -> bool:
    """Logs a click unless the same visitor clicked this link within dedupe_seconds."""
    now = datetime.now(timezone.utc)
    visitor_hash = build_visitor_hash(ip_address, user_agent)
    cutoff = now - timedelta(seconds=dedupe_seconds)

    recent_duplicate = (
        db.query(ClickEvent.id)
        .filter(
            ClickEvent.link_id == link.id,
            ClickEvent.visitor_hash == visitor_hash,
            ClickEvent.clicked_at >= cutoff,
        )
        .first()
    )
    if recent_duplicate:
        return False

    effective_source = (src.strip() if src else None) or link.source_tag or "direct"

    event = ClickEvent(
        link_id=link.id,
        source_tag=effective_source[:50],
        visitor_hash=visitor_hash,
        referrer=referrer,
        clicked_at=now,
    )
    db.add(event)
    db.commit()
    return True
