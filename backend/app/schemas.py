import re
from datetime import datetime
from typing import Annotated, Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SubscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str = Field(min_length=1, max_length=32)
    payment_method_token: Literal["pm_demo", "pm_declined", "pm_pending", "pm_timeout"] = Field(repr=False)


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    price: int = Field(gt=0)
    currency: str
    period: str
    features: list[str]


class SubscriptionResponse(BaseModel):
    subscription_id: str
    plan: PlanResponse
    status: str
    started_at: Optional[datetime]
    expires_at: Optional[datetime]
    auto_renew: bool



class SubscriptionCheckoutResponse(SubscriptionResponse):
    payment_id: str


DatabaseId = Annotated[int, Field(gt=0, le=2**63 - 1)]
PageNumber = Annotated[int, Field(gt=0, le=(2**63 - 1) // 50)]


class NewsFeedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: PageNumber = 1
    cursor: Optional[PageNumber] = None
    limit: int = Field(12, ge=1, le=50)
    query: Optional[str] = Field(None, max_length=500)
    category_id: Optional[DatabaseId] = None
    tag_id: Optional[DatabaseId] = None
    region_id: Optional[DatabaseId] = None
    language_code: Optional[str] = Field(None, max_length=10)
    source_id: Optional[DatabaseId] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    sort_by: str = Field("recent", pattern="^(recent|popular|recommendations)$")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- Auth & users ----------------
class EmailPayload(BaseModel):
    email: str = Field(max_length=255)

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


class RefreshRequest(BaseModel):
    refresh_token: str


class PersonalResourceRequest(BaseModel):
    user_id: Optional[DatabaseId] = None


class PasswordChangeRequest(PersonalResourceRequest):

    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class EmailChangeRequest(PersonalResourceRequest):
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
def reject_null(value):
    if value is None:
        raise ValueError("Expected a non-null value")
    return value


class RegionBase(BaseModel):
    name: str
    code: str
    description: Optional[str] = None


class RegionCreate(RegionBase):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=20)


class RegionUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    code: Optional[str] = Field(None, min_length=1, max_length=20)
    description: Optional[str] = None

    _reject_null = field_validator('name', 'code')(reject_null)


class RegionOut(ORMModel, RegionBase):
    id: int


class LanguageBase(BaseModel):
    name: str
    code: str


class LanguageCreate(LanguageBase):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=10)


class LanguageUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    code: Optional[str] = Field(None, min_length=1, max_length=10)

    _reject_null = field_validator('name', 'code')(reject_null)


class LanguageOut(ORMModel, LanguageBase):
    id: int


class CategoryBase(BaseModel):
    name: str
    slug: str


class CategoryCreate(CategoryBase):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=100)


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    slug: Optional[str] = Field(None, min_length=1, max_length=100)

    _reject_null = field_validator('name', 'slug')(reject_null)


class CategoryOut(ORMModel, CategoryBase):
    id: int


class TagBase(BaseModel):
    name: str
    slug: str
    is_system: bool = False


class TagCreate(TagBase):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=100)


class TagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    slug: Optional[str] = Field(None, min_length=1, max_length=100)
    is_system: Optional[bool] = None

    _reject_null = field_validator('name', 'slug', 'is_system')(reject_null)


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

    _reject_null = field_validator(
        "type", "url", "name", "parse_frequency", "status", "legal_consent_flag", "source_quality_score"
    )(reject_null)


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
    title: str = Field(min_length=1, max_length=500)
    original_url: str = Field(min_length=1, max_length=1000)
    snippet: Optional[str] = Field(None, max_length=600)
    image_url: Optional[str] = Field(None, max_length=1000)
    language_code: str = Field("ru", min_length=1, max_length=10)
    source_id: DatabaseId
    category_id: Optional[DatabaseId] = None
    region_id: Optional[DatabaseId] = None
    tag_ids: List[DatabaseId] = Field(default_factory=list)


class TelegramEntity(BaseModel):
    type: str
    offset: int
    length: int
    url: Optional[str] = None


class TelegramMedia(BaseModel):
    type: str
    url: Optional[str] = None


class TelegramMetadata(BaseModel):
    entities: List[TelegramEntity] = Field(default_factory=list)
    media: List[TelegramMedia] = Field(default_factory=list)
    forward_origin: Optional[dict] = None
    post_kind: Optional[str] = None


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
    deleted: bool = False
    raw_message_ref: Optional[str] = None
    telegram_metadata: Optional[TelegramMetadata] = None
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
class BookmarkCreate(PersonalResourceRequest):
    news_id: DatabaseId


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
    status: str = "ok"
    is_fallback: bool = False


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
class UserPreferencesUpdate(PersonalResourceRequest):
    muted_sources: Optional[List[DatabaseId]] = None
    favorite_tags: Optional[List[DatabaseId]] = None
    favorite_categories: Optional[List[DatabaseId]] = None
    sensitive_categories_opt_in: Optional[bool] = None


class UserPreferencesOut(BaseModel):
    user_id: int
    muted_sources: List[int]
    favorite_tags: List[int]
    favorite_categories: List[int]
    sensitive_categories_opt_in: bool


class SavedFilterCreate(PersonalResourceRequest):
    name: str = Field(min_length=1, max_length=100)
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
