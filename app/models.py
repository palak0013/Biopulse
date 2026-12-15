from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True,index=True, nullable=True)
    handle = Column(String(50), unique=True, nullable=False, index=True)
    bio = Column(Text, nullable=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # One User -> Many Links
    links = relationship("Link", back_populates="owner", cascade="all, delete-orphan")


class Link(Base):
    __tablename__ = "links"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slug = Column(String(32), unique=True, nullable=False, index=True)
    title = Column(String(120), nullable=False)
    target_url = Column(Text, nullable=False)
    source_tag = Column(String(50), nullable=True)

    # Optional time-window controls (UTC)
    starts_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    owner = relationship("User", back_populates="links")
    clicks = relationship(
        "ClickEvent", back_populates="link", cascade="all, delete-orphan"
    )


class ClickEvent(Base):
    __tablename__ = "click_events"

    id = Column(Integer, primary_key=True, index=True)
    link_id = Column(
        Integer, ForeignKey("links.id", ondelete="CASCADE"), nullable=False
    )
    source_tag = Column(String(50), nullable=True)
    visitor_hash = Column(String(64), nullable=True, index=True)
    referrer = Column(Text, nullable=True)
    clicked_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    # Many ClickEvents -> One Link
    link = relationship("Link", back_populates="clicks")

    # Composite index for fast time-window analytics & duplicate-click checks
    __table_args__ = (
        Index("ix_click_events_link_id_clicked_at", "link_id", "clicked_at"),
    )
