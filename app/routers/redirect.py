from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Link
from app.services import get_link_status, record_click_if_unique

router = APIRouter(tags=["Redirect"])


@router.get("/r/{slug}")
def redirect_to_target(
    slug: str,
    request: Request,
    src: Optional[str] = Query(default=None, max_length=50),
    db: Session = Depends(get_db),
):
    link = db.query(Link).filter(Link.slug == slug).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This link does not exist or its URL has been regenerated.",
        )

    link_status = get_link_status(link)
    if link_status != "active":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"This link is currently {link_status} and cannot be accessed.",
        )

    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    referrer = request.headers.get("referer")

    record_click_if_unique(
        db=db,
        link=link,
        src=src,
        ip_address=client_ip,
        user_agent=user_agent,
        referrer=referrer,
    )

    return RedirectResponse(
        url=link.target_url,
        status_code=status.HTTP_302_FOUND,
    )
