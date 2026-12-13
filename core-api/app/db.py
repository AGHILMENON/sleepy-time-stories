import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

load_dotenv()  # reads agent-api/.env so DATABASE_URL is available


class Base(DeclarativeBase):
    """Every table class inherits from this."""


def now() -> datetime:
    return datetime.now(timezone.utc)


class ParentRow(Base):
    """One row per parent account. Only the parent's email, never the child's name."""

    __tablename__ = "parents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    consents: Mapped[list["ConsentRow"]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
        order_by="ConsentRow.accepted_at",
    )
    # Deleting a parent deletes all their plans (and each plan's nights).
    plans: Mapped[list["PlanRow"]] = relationship(cascade="all, delete-orphan")


class ConsentRow(Base):
    """Proof that a parent accepted the privacy notice: which version and when."""

    __tablename__ = "consents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parent_id: Mapped[str] = mapped_column(ForeignKey("parents.id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(20))
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    parent: Mapped[ParentRow] = relationship(back_populates="consents")


class PlanRow(Base):
    """One row per weekly plan. No child names are stored here."""

    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("parents.id", ondelete="CASCADE"), index=True, default=None
    )
    title: Mapped[str] = mapped_column(Text)
    goal: Mapped[str] = mapped_column(String(40))
    age_band: Mapped[str] = mapped_column(String(10))
    hero: Mapped[str] = mapped_column(String(40))
    place: Mapped[str] = mapped_column(String(40))
    agent_note: Mapped[str] = mapped_column(Text, default="")
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    nights: Mapped[list["NightRow"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="NightRow.night",
    )


class NightRow(Base):
    """One row per night. A plan has 7 of these."""

    __tablename__ = "nights"

    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True)
    night: Mapped[int] = mapped_column(Integer, primary_key=True)
    beat: Mapped[str] = mapped_column(Text)
    minutes: Mapped[int] = mapped_column(Integer)
    music_mood: Mapped[str | None] = mapped_column(String(20))
    outcome: Mapped[str | None] = mapped_column(String(20))
    extra_calm: Mapped[bool] = mapped_column(Boolean, default=False)
    story_title: Mapped[str | None] = mapped_column(Text)
    audio_url: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)

    plan: Mapped[PlanRow] = relationship(back_populates="nights")


def make_engine(url: str | None = None):
    url = url or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Add it to agent-api/.env")
    return create_engine(url, pool_pre_ping=True)


def create_tables(engine) -> None:
    Base.metadata.create_all(engine)  # only creates tables that don't exist yet