
import secrets
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Link, User
from app.schemas import (
    LinkCreate,
    LinkResponse,
    LinkUpdate,
    PublicBioResponse,
    PublicLinkItem,
)
from app.services import get_link_status, is_link_live

router = APIRouter(tags=["Links"])


def generate_unique_slug(db: Session, length: int = 7) -> str:
    while True:
        candidate = secrets.token_urlsafe(6)[:length]
        exists = db.query(Link.id).filter(Link.slug == candidate).first()
        if not exists:
            return candidate


def to_link_response(link: Link) -> LinkResponse:
    item = LinkResponse.model_validate(link)
    item.status = get_link_status(link)
    return item


def get_owned_link_or_403(link_id: int, current_user: User, db: Session) -> Link:
    link = db.query(Link).filter(Link.id == link_id).first()
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found.")
    if link.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this link.",
        )
    return link


@router.post(
    "/users/{handle}/links",
    response_model=LinkResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_link(
    handle: str,
    payload: LinkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.handle != handle.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only add links to your own profile.",
        )

    link = Link(
        user_id=current_user.id,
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
    return to_link_response(link)


@router.get("/users/{handle}/links", response_model=List[LinkResponse])
def list_user_links(
    handle: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.handle != handle.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own studio links.",
        )

    links = (
        db.query(Link)
        .filter(Link.user_id == current_user.id)
        .order_by(Link.created_at.desc())
        .all()
    )
    return [to_link_response(link) for link in links]


@router.patch("/links/{link_id}", response_model=LinkResponse)
def update_link(
    link_id: int,
    payload: LinkUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    link = get_owned_link_or_403(link_id, current_user, db)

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
    return to_link_response(link)


@router.post("/links/{link_id}/regenerate", response_model=LinkResponse)
def regenerate_link_slug(
    link_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    link = get_owned_link_or_403(link_id, current_user, db)
    link.slug = generate_unique_slug(db)
    db.commit()
    db.refresh(link)
    return to_link_response(link)


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    link_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    link = get_owned_link_or_403(link_id, current_user, db)
    db.delete(link)
    db.commit()
    return None


@router.get("/public/{handle}", response_model=PublicBioResponse)
def get_public_bio(handle: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.handle == handle.lower()).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '@{handle}' not found.",
        )

    all_links = (
        db.query(Link)
        .filter(Link.user_id == user.id)
        .order_by(Link.created_at.desc())
        .all()
    )

    live_links = [
        PublicLinkItem(
            slug=link.slug,
            title=link.title,
            target_url=link.target_url,
            source_tag=link.source_tag,
        )
        for link in all_links
        if is_link_live(link)
    ]

    return PublicBioResponse(handle=user.handle, bio=user.bio, links=live_links)
