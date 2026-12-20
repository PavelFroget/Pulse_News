from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.db.database import Base


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (CheckConstraint("price > 0"), CheckConstraint("period IN ('month', 'year')"))

    id = Column(String(32), primary_key=True)
    name = Column(String(80), nullable=False)
    price = Column(Integer, nullable=False)  # minor currency units
    currency = Column(String(3), nullable=False)
    period = Column(String(8), nullable=False)
    features = Column(JSON, nullable=False)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # Only the current checkout/contract reserves the owner's slot.
    owner_slot = Column(Integer, unique=True)
    plan_id = Column(String(32), ForeignKey("plans.id"), nullable=False)
    plan = relationship("Plan")
    started_at = Column(DateTime)
    expires_at = Column(DateTime)
    auto_renew = Column(Boolean, nullable=False, default=True)
    payment_method_token = Column(String(128))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key"),
        CheckConstraint("amount > 0"),
        CheckConstraint("period IN ('month', 'year')"),
    )

    id = Column(String(36), primary_key=True)
    subscription_id = Column(String(36), ForeignKey("subscriptions.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    request_key = Column(String(160), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    amount = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False)
    period = Column(String(8), nullable=False)
    status = Column(String(16), nullable=False, default="pending")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    paid_until = Column(DateTime)


class PaymentEvent(Base):
    __tablename__ = "payment_events"

    event_id = Column(String(255), primary_key=True)
    payment_id = Column(String(36), ForeignKey("payments.id"), nullable=False)


news_tags = Table(
    "news_tags",
    Base.metadata,
    Column("news_id", Integer, ForeignKey("news.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)

news_categories = Table(
    "news_categories",
    Base.metadata,
    Column("news_id", Integer, ForeignKey("news.id", ondelete="CASCADE"), primary_key=True),
    Column("category_id", Integer, ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True),
)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    description = Column(String(255), nullable=True)

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, default=2)
    status = Column(String(50), nullable=False, default="active")  # active | inactive | banned
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    role = relationship("Role", back_populates="users", lazy="joined")
    bookmarks = relationship("Bookmark", back_populates="user", cascade="all, delete-orphan")
    view_history = relationship("ViewHistory", back_populates="user", cascade="all, delete-orphan")
    preferences = relationship(
        "UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    saved_filters = relationship("SavedFilter", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    consents = relationship("UserConsent", back_populates="user", cascade="all, delete-orphan")
    reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan")
    request_window = relationship("UserRequestWindow", uselist=False, cascade="all, delete-orphan")


class UserRequestWindow(Base):
    __tablename__ = "user_request_windows"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    accepted = Column(JSON, nullable=False)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    refresh_token_hash = Column(String(255), nullable=False)
    device_info = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="sessions")


class UserConsent(Base):
    __tablename__ = "user_consents"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    terms_version = Column(String(50), nullable=False, default="2026-01")
    personal_data_consent = Column(Boolean, default=True, nullable=False)
    marketing_consent = Column(Boolean, default=False, nullable=False)
    accepted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_hash = Column(String(128), nullable=True)

    user = relationship("User", back_populates="consents")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False, nullable=False)

    user = relationship("User", back_populates="reset_tokens")


class Region(Base):
    __tablename__ = "regions"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    description = Column(String(255), nullable=True)

    news = relationship("News", back_populates="region")


class Language(Base):
    __tablename__ = "languages"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(10), unique=True, nullable=False)


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    slug = Column(String(100), unique=True, index=True, nullable=False)

    news_items = relationship("News", back_populates="category")


class Tag(Base):
    __tablename__ = "tags"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    slug = Column(String(100), unique=True, index=True, nullable=False)
    is_system = Column(Boolean, default=False, nullable=False)

    news = relationship("News", secondary=news_tags, back_populates="tags")


class Source(Base):
    __tablename__ = "sources"

    id = Column(Integer, primary_key=True)
    type = Column(String(50), nullable=False)  # web | rss | telegram
    url = Column(String(500), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    parse_frequency = Column(Integer, default=60, nullable=False)
    status = Column(String(50), default="active", nullable=False)  # active | paused | error | suspended
    last_parsed_at = Column(DateTime, nullable=True)
    legal_consent_flag = Column(Boolean, default=True, nullable=False)
    editorial_policy_url = Column(String(500), nullable=True)
    geo_scope = Column(String(100), nullable=True)
    source_quality_score = Column(Float, default=0.8, nullable=False)
    telegram_channel_id = Column(String(100), nullable=True)
    access_method = Column(String(50), default="scraper", nullable=True)
    auth_error_count = Column(Integer, default=0, nullable=False)
    retry_after_at = Column(DateTime, nullable=True)
    gap_started_at = Column(DateTime, nullable=True)
    pending_gap_ids = Column(JSON, nullable=True)
    gap_cutoff_id = Column(Integer, default=0, nullable=False)

    news = relationship("News", back_populates="source")


class News(Base):
    __tablename__ = "news"

    id = Column(Integer, primary_key=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True, index=True)
    region_id = Column(Integer, ForeignKey("regions.id"), nullable=True, index=True)

    title = Column(String(500), nullable=False, index=True)
    content = Column(Text, nullable=True)
    snippet = Column(String(600), nullable=True)
    image_url = Column(String(1000), nullable=True)
    original_url = Column(String(1000), nullable=False)
    original_url_key = Column(String(64), unique=True, index=True, nullable=True)
    content_hash = Column(String(64), unique=True, index=True, nullable=False)
    published_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    cluster_id = Column(Integer, nullable=True, index=True)
    canonical_news_id = Column(Integer, ForeignKey("news.id", ondelete="SET NULL"), nullable=True)
    external_message_id = Column(String(100), nullable=True)
    raw_message_ref = Column(String(255), nullable=True)
    telegram_metadata = Column(JSON, nullable=True)
    language_code = Column(String(10), default="ru", nullable=False)
    is_explicit = Column(Boolean, default=False, nullable=False)
    clickbait_score = Column(Float, default=0.0, nullable=False)
    views_count = Column(Integer, default=0, nullable=False)
    content_status = Column(String(30), default="active", nullable=False)  # active | blocked | deleted
    quality_score = Column(Float, default=0.8, nullable=False)

    source = relationship("Source", back_populates="news", lazy="joined")
    category = relationship("Category", back_populates="news_items", lazy="joined")
    region = relationship("Region", back_populates="news", lazy="joined")
    tags = relationship("Tag", secondary=news_tags, back_populates="news", lazy="selectin")
    bookmarks = relationship("Bookmark", back_populates="news", cascade="all, delete-orphan")
    view_history = relationship("ViewHistory", back_populates="news", cascade="all, delete-orphan")
    canonical = relationship("News", remote_side=[id], foreign_keys=[canonical_news_id])

    @property
    def deleted(self) -> bool:
        return self.content_status == "deleted"


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    news_id = Column(Integer, ForeignKey("news.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("user_id", "news_id", name="uq_user_news_bookmark"),)

    user = relationship("User", back_populates="bookmarks")
    news = relationship("News", back_populates="bookmarks")


class ViewHistory(Base):
    __tablename__ = "view_history"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    news_id = Column(Integer, ForeignKey("news.id", ondelete="CASCADE"), nullable=False, index=True)
    viewed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    dwell_ms = Column(Integer, default=0, nullable=True)
    viewport_position = Column(Float, default=0.0, nullable=True)

    user = relationship("User", back_populates="view_history")
    news = relationship("News", back_populates="view_history")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    muted_sources = Column(Text, default="[]", nullable=False)
    favorite_tags = Column(Text, default="[]", nullable=False)
    favorite_categories = Column(Text, default="[]", nullable=False)
    sensitive_categories_opt_in = Column(Boolean, default=False, nullable=False)
    ai_usage_date = Column(String(10), nullable=True)
    ai_usage_count = Column(Integer, default=0, nullable=False)

    user = relationship("User", back_populates="preferences")


class SavedFilter(Base):
    __tablename__ = "saved_filters"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    filter_payload = Column(Text, nullable=False)
    notifications_enabled = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="saved_filters")


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    # Zero scopes public registrations; authenticated users have positive IDs.
    user_id = Column(Integer, primary_key=True)
    endpoint = Column(String(128), primary_key=True)
    key = Column(String(36), primary_key=True)
    request_hash = Column(String(64), nullable=False)
    response = Column(Text)
    created_at = Column(DateTime, nullable=False, index=True)


class TelegramPostEvent(Base):
    """Outbox event published after a new Telegram post is persisted."""
    __tablename__ = "telegram_post_events"

    id = Column(Integer, primary_key=True)
    event_type = Column(String(64), default="telegram.post.created", nullable=False, index=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    news_id = Column(Integer, ForeignKey("news.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_message_ref = Column(String(255), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class NewsFingerprint(Base):
    __tablename__ = "news_hashes"

    news_id = Column(Integer, ForeignKey("news.id", ondelete="CASCADE"), primary_key=True)
    vector = Column(JSON, nullable=False)


class ParseRun(Base):
    """Persisted state of a background catalog parsing run."""

    __tablename__ = "parse_runs"

    id = Column(Integer, primary_key=True)
    status = Column(String(20), default="running", nullable=False, index=True)  # running | completed | failed
    include_telegram = Column(Boolean, default=False, nullable=False)
    total_sources = Column(Integer, default=0, nullable=False)
    processed_sources = Column(Integer, default=0, nullable=False)
    current_source = Column(String(255), nullable=True)
    created = Column(Integer, default=0, nullable=False)
    duplicates = Column(Integer, default=0, nullable=False)
    deleted = Column(Integer, default=0, nullable=False)
    errors = Column(Integer, default=0, nullable=False)
    results = Column(JSON, nullable=True)
    pending_source_ids = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
