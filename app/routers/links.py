import secrets
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Link, User
from app.schemas import LinkCreate, LinkResponse, LinkUpdate

router = APIRouter(tags=["Links"])


def generate_unique_slug(db: Session, length: int = 7) -> str:
    """Generates a URL-safe short slug and ensures it doesn't collide in DB."""
    while True:
        candidate = secrets.token_urlsafe(6)[:length]
        exists = db.query(Link.id).filter(Link.slug == candidate).first()
        if not exists:
            return candidate


@router.post(
    "/users/{handle}/links",
    response_model=LinkResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_link(handle: str, payload: LinkCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.handle == handle.lower()).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '@{handle}' not found.",
        )

    link = Link(
        user_id=user.id,
        slug=generate_unique_slug(db),
        title=payload.title.strip(),
        target_url=str(payload.target_url),
        source_tag=payload.source_tag.strip() if payload.source_tag else None,
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        is_active=payload.is_active,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


@router.get("/users/{handle}/links", response_model=List[LinkResponse])
def list_user_links(handle: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.handle == handle.lower()).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '@{handle}' not found.",
        )
    return (
        db.query(Link)
        .filter(Link.user_id == user.id)
        .order_by(Link.created_at.desc())
        .all()
    )


@router.patch("/links/{link_id}", response_model=LinkResponse)
def update_link(link_id: int, payload: LinkUpdate, db: Session = Depends(get_db)):
    link = db.query(Link).filter(Link.id == link_id).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link not found.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if "target_url" in update_data and update_data["target_url"] is not None:
        update_data["target_url"] = str(update_data["target_url"])

    new_starts = update_data.get("starts_at", link.starts_at)
    new_expires = update_data.get("expires_at", link.expires_at)
    if new_starts and new_expires and new_expires <= new_starts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="expires_at must be later than starts_at.",
        )

    for key, value in update_data.items():
        setattr(link, key, value)

    db.commit()
    db.refresh(link)
    return link


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(link_id: int, db: Session = Depends(get_db)):
    link = db.query(Link).filter(Link.id == link_id).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Link not found.",
        )
    db.delete(link)
    db.commit()
    return None
