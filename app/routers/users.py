from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import UserCreate, UserResponse

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    existing = (
        db.query(User)
        .filter((User.handle == payload.handle) | (User.email == payload.email))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this handle or email already exists.",
        )

    user = User(
        email=payload.email.strip().lower(),
        handle=payload.handle.strip().lower(),
        bio=payload.bio,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/{handle}", response_model=UserResponse)
def get_user(handle: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.handle == handle.lower()).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '@{handle}' not found.",
        )
    return user
