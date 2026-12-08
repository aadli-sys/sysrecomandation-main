import os
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True)
    password_hash: Mapped[str] = mapped_column(String)
    interests: Mapped[list] = mapped_column(JSON, default=list)
    role: Mapped[str] = mapped_column(String, default='learner', server_default='learner')


class Course(Base):
    __tablename__ = 'courses'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String)
    archived: Mapped[bool] = mapped_column(default=False, server_default='false')


class AuthSession(Base):
    __tablename__ = 'auth_sessions'
    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Resource(Base):
    __tablename__ = 'resources'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(String)
    topic: Mapped[str] = mapped_column(String)
    level: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    duration: Mapped[float] = mapped_column(Float, default=0)
    url: Mapped[str] = mapped_column(String)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    course_id: Mapped[str | None] = mapped_column(ForeignKey('courses.id'))
    object_key: Mapped[str | None] = mapped_column(String)
    archived: Mapped[bool] = mapped_column(default=False, server_default='false')

    # AniMatch metadata (migration 0004)
    slug: Mapped[str | None] = mapped_column(String, index=True)
    media_type: Mapped[str] = mapped_column(String, default='anime', server_default='anime')
    format: Mapped[str] = mapped_column(String, default='TV', server_default='TV')
    english_title: Mapped[str] = mapped_column(String, default='', server_default='')
    japanese_title: Mapped[str] = mapped_column(String, default='', server_default='')
    genres: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[float] = mapped_column(Float, default=0.0, server_default='0')
    members_count: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    release_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String, default='Finished', server_default='Finished')
    episodes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chapters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    studio: Mapped[str] = mapped_column(String, default='', server_default='')
    poster_url: Mapped[str] = mapped_column(String, default='', server_default='')


class LearningSession(Base):
    __tablename__ = 'learning_sessions'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    resource_id: Mapped[str] = mapped_column(ForeignKey('resources.id'))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now)


class Event(Base):
    __tablename__ = 'interaction_events'
    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    resource_id: Mapped[str] = mapped_column(ForeignKey('resources.id'), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey('learning_sessions.id'))
    sequence: Mapped[int]
    event_type: Mapped[str] = mapped_column(String)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    position_seconds: Mapped[float] = mapped_column(Float)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class Feedback(Base):
    __tablename__ = 'feedback'
    __table_args__ = (UniqueConstraint('user_id', 'resource_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    resource_id: Mapped[str] = mapped_column(ForeignKey('resources.id'))
    useful: Mapped[bool | None]
    favorite: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    watchlist_status: Mapped[str | None] = mapped_column(String, nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, server_default='0')


class IngestionRecord(Base):
    __tablename__ = 'ingestion_records'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    accepted: Mapped[int]
    duplicate: Mapped[int]
    rejected: Mapped[int]


class DataPolicy(Base):
    __tablename__ = 'data_policy'
    id: Mapped[int] = mapped_column(primary_key=True)
    retention_days: Mapped[int] = mapped_column(default=90)
    enabled: Mapped[bool] = mapped_column(default=False)
    pseudonym_key: Mapped[str] = mapped_column(String)


def database(url=None):
    url = url or os.getenv('DATABASE_URL', 'sqlite:///./learning.db')
    kwargs = {'connect_args': {'check_same_thread': False}} if url.startswith('sqlite') else {}
    engine = create_engine(url, **kwargs)
    return engine, sessionmaker(engine, expire_on_commit=False)
