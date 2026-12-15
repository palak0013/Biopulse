from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.models import User
from app.schemas import TokenResponse, UserLogin, UserRegister

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegister, db: Session = Depends(get_db)):
    clean_handle = payload.handle.strip().lower()
    existing = db.query(User).filter(User.handle == clean_handle).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Handle '@{clean_handle}' is already taken.",
        )

    user = User(
        handle=clean_handle,
        bio=payload.bio.strip() if payload.bio else None,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.handle)
    return TokenResponse(access_token=token, handle=user.handle, bio=user.bio)


@router.post("/login", response_model=TokenResponse)
def login_user(payload: UserLogin, db: Session = Depends(get_db)):
    clean_handle = payload.handle.strip().lower()
    user = db.query(User).filter(User.handle == clean_handle).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid handle or password.",
        )

    token = create_access_token(user.handle)
    return TokenResponse(access_token=token, handle=user.handle, bio=user.bio)


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "handle": current_user.handle,
        "bio": current_user.bio,
    }
