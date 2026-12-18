import re
from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- Auth & users ----------------
class EmailPayload(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = (value or "").strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
            raise ValueError("Некорректный email")
        return value


class UserRegister(EmailPayload):
    password: str = Field(min_length=8, max_length=128)
    consent: bool = True


class UserLogin(EmailPayload):
    password: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class EmailChangeRequest(BaseModel):
    new_email: str
    password: str

    @field_validator("new_email")
    @classmethod
    def validate_new_email(cls, value: str) -> str:
        value = (value or "").strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
            raise ValueError("Некорректный email")
        return value


class PasswordResetRequest(EmailPayload):
    pass


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class RoleOut(ORMModel):
    id: int
    name: str
    description: Optional[str] = None


class UserOut(ORMModel):
    id: int
    email: str
    role_id: int
    role: Optional[RoleOut] = None
    status: str
    created_at: datetime


class TokenPair(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenResponse(TokenPair):
    user: UserOut


class SessionOut(ORMModel):
    id: int
    device_info: Optional[str] = None
    created_at: datetime
    expires_at: datetime
    is_active: bool


# ---------------- Catalog ----------------
class RegionBase(BaseModel):
    name: str
    code: str
    description: Optional[str] = None


class RegionCreate(RegionBase):
    pass


class RegionUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None


class RegionOut(ORMModel, RegionBase):
    id: int


class LanguageBase(BaseModel):
    name: str
    code: str


class LanguageCreate(LanguageBase):
    pass


class LanguageUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None


class LanguageOut(ORMModel, LanguageBase):
    id: int


class CategoryBase(BaseModel):
    name: str
    slug: str


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None


class CategoryOut(ORMModel, CategoryBase):
    id: int


class TagBase(BaseModel):
    name: str
    slug: str
    is_system: bool = False


class TagCreate(TagBase):
    pass


class TagUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    is_system: Optional[bool] = None


class TagOut(ORMModel, TagBase):
    id: int


class SourceBase(BaseModel):
    type: str = "web"
    url: str
    name: str
    parse_frequency: int = 60
    status: str = "active"
    legal_consent_flag: bool = True
    editorial_policy_url: Optional[str] = None
    geo_scope: Optional[str] = "Мир"
    source_quality_score: float = 0.8
    telegram_channel_id: Optional[str] = None
    access_method: Optional[str] = "scraper"


class SourceCreate(SourceBase):
    pass


class SourceUpdate(BaseModel):
    type: Optional[str] = None
    url: Optional[str] = None
    name: Optional[str] = None
    parse_frequency: Optional[int] = None
    status: Optional[str] = None
    legal_consent_flag: Optional[bool] = None
    editorial_policy_url: Optional[str] = None
    geo_scope: Optional[str] = None
    source_quality_score: Optional[float] = None
    telegram_channel_id: Optional[str] = None
    access_method: Optional[str] = None


class SourceOut(ORMModel, SourceBase):
    id: int
    last_parsed_at: Optional[datetime] = None


# ---------------- News ----------------
class NewsBase(BaseModel):
    title: str
    content: Optional[str] = None
    snippet: Optional[str] = None
    image_url: Optional[str] = None
    original_url: str
    source_id: int
    category_id: Optional[int] = None
    region_id: Optional[int] = None
    language_code: str = "ru"
    published_at: Optional[datetime] = None
    is_explicit: bool = False
    clickbait_score: float = 0.0


class NewsCreate(NewsBase):
    tag_ids: List[int] = Field(default_factory=list)


class NewsOut(ORMModel):
    id: int
    title: str
    snippet: Optional[str] = None
    content: Optional[str] = None
    image_url: Optional[str] = None
    original_url: str
    published_at: datetime
    created_at: datetime
    views_count: int
    clickbait_score: float
    is_explicit: bool
    language_code: str
    cluster_id: Optional[int] = None
    canonical_news_id: Optional[int] = None
    content_status: str = "active"
    source: Optional[SourceOut] = None
    category: Optional[CategoryOut] = None
    region: Optional[RegionOut] = None
    tags: List[TagOut] = Field(default_factory=list)
    is_bookmarked: bool = False


class NewsFeedResponse(BaseModel):
    items: List[NewsOut]
    total: int
    page: int
    limit: int
    total_pages: int
    next_cursor: Optional[int] = None


class ShareInfo(BaseModel):
    news_id: int
    title: str
    url: str
    telegram_url: str
    vk_url: str
    whatsapp_url: str
    twitter_url: str


class AiSummaryResponse(BaseModel):
    news_id: int
    title: str
    summary: str
    key_points: List[str]
    model_version: str
    quota_left: Optional[int] = None


# ---------------- Bookmarks ----------------
class BookmarkCreate(BaseModel):
    news_id: int


class BookmarkOut(ORMModel):
    id: int
    news_id: int
    news: NewsOut
    created_at: datetime


# ---------------- ML ----------------
class MLAnalyzeRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=1000)
    content: Optional[str] = Field(None, max_length=20000)
    raw_date: Optional[str] = Field(None, max_length=100)


class MLAnalyzeResponse(BaseModel):
    language: str
    region: str
    category: str
    tags: List[str]
    clickbait_score: float
    is_explicit: bool
    estimated_read_time_min: int
    published_at: datetime
    simhash: Optional[str] = None


class MLDeduplicateRequest(BaseModel):
    title1: str = Field(..., min_length=1, max_length=1000)
    content1: Optional[str] = Field("", max_length=20000)
    title2: str = Field(..., min_length=1, max_length=1000)
    content2: Optional[str] = Field("", max_length=20000)
    threshold: Optional[float] = Field(0.60, ge=0.0, le=1.0)


class MLDeduplicateResponse(BaseModel):
    is_duplicate: bool
    similarity_score: float
    threshold: float
    title_similarity: float
    content_similarity: float
    simhash_similarity: float
    simhash1: str
    simhash2: str
    hamming_distance: int
    status: str = "ok"


class MLSimHashRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)


class MLSimHashResponse(BaseModel):
    simhash: str
    simhash_int: int


# ---------------- Preferences ----------------
class UserPreferencesUpdate(BaseModel):
    muted_sources: Optional[List[int]] = None
    favorite_tags: Optional[List[int]] = None
    favorite_categories: Optional[List[int]] = None
    sensitive_categories_opt_in: Optional[bool] = None


class UserPreferencesOut(BaseModel):
    user_id: int
    muted_sources: List[int]
    favorite_tags: List[int]
    favorite_categories: List[int]
    sensitive_categories_opt_in: bool


class SavedFilterCreate(BaseModel):
    name: str
    filter_payload: dict[str, Any]
    notifications_enabled: bool = False


class SavedFilterOut(ORMModel):
    id: int
    name: str
    filter_payload: str
    notifications_enabled: bool
    created_at: datetime


# ---------------- Admin ----------------
class AdminUserUpdate(BaseModel):
    role: Optional[str] = None
    status: Optional[str] = None


class AdminStats(BaseModel):
    news_total: int
    news_published_today: int
    sources_total: int
    sources_active: int
    users_total: int
    categories_total: int
    tags_total: int
    bookmarks_total: int
    views_total: int
    last_parse_at: Optional[datetime] = None
