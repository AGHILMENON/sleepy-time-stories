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


class PlanRow(Base):
    """One row per weekly plan. No child names are stored here."""

    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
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