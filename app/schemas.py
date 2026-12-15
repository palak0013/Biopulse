from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, HttpUrl, model_validator


# ---------- USER SCHEMAS ----------
class UserCreate(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    handle: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-z0-9_-]+$")
    bio: Optional[str] = Field(default=None, max_length=300)


class UserResponse(BaseModel):
    id: int
    email: str
    handle: str
    bio: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
    
class UserRegister(BaseModel):
    handle: str = Field(..., min_length=2, max_length=40, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(..., min_length=6, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=280)


class UserLogin(BaseModel):
    handle: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    handle: str
    bio: Optional[str] = None



# ---------- LINK SCHEMAS ----------
class LinkCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    target_url: HttpUrl
    source_tag: Optional[str] = Field(default=None, max_length=50)
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: bool = True

    @model_validator(mode="after")
    def check_time_window(self):
        if self.starts_at and self.expires_at and self.expires_at <= self.starts_at:
            raise ValueError("expires_at must be later than starts_at")
        return self


class LinkUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    target_url: Optional[HttpUrl] = None
    source_tag: Optional[str] = Field(default=None, max_length=50)
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: Optional[bool] = None


class LinkResponse(BaseModel):
    id: int
    user_id: int
    slug: str
    title: str
    target_url: str
    source_tag: Optional[str]
    starts_at: Optional[datetime]
    expires_at: Optional[datetime]
    is_active: bool
    status: str = "active"
    created_at: datetime

    model_config = {"from_attributes": True}
    
# ---------- ANALYTICS SCHEMAS ----------
class LinkAnalyticsItem(BaseModel):
    link_id: int
    slug: str
    title: str
    status: str
    total_clicks: int
    last_24h_clicks: int


class SourceBreakdownItem(BaseModel):
    source_tag: str
    clicks: int


class UserAnalyticsResponse(BaseModel):
    handle: str
    total_links: int
    active_links: int
    total_clicks: int
    links_breakdown: list[LinkAnalyticsItem]
    sources_breakdown: list[SourceBreakdownItem]
    
    
class PublicLinkItem(BaseModel):
    slug: str
    title: str
    target_url: str
    source_tag: Optional[str]


class PublicBioResponse(BaseModel):
    handle: str
    bio: Optional[str]
    links: list[PublicLinkItem]

