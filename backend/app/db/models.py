from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, IdMixin, JSONType, utcnow


class User(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="hi-Latn")

    sessions: Mapped[list[AssessmentSession]] = relationship(back_populates="user")


class AssessmentSession(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "sessions"

    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    session_status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    current_pathway: Mapped[str | None] = mapped_column(String(48))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User | None] = relationship(back_populates="sessions")
    profile: Mapped[BusinessProfile | None] = relationship(
        back_populates="session", cascade="all, delete-orphan", uselist=False
    )
    facts: Mapped[list[BusinessFact]] = relationship(back_populates="session", cascade="all, delete-orphan")
    documents: Mapped[list[Document]] = relationship(back_populates="session", cascade="all, delete-orphan")
    decisions: Mapped[list[GSTDecisionRecord]] = relationship(back_populates="session", cascade="all, delete-orphan")


class BusinessProfile(IdMixin, Base):
    __tablename__ = "business_profiles"

    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), unique=True, nullable=False)
    business_name: Mapped[str | None] = mapped_column(String(200))
    business_type: Mapped[str | None] = mapped_column(String(120))
    annual_turnover: Mapped[int | None] = mapped_column(BigInteger)
    state: Mapped[str | None] = mapped_column(String(80))
    district: Mapped[str | None] = mapped_column(String(80))
    product_category: Mapped[str | None] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    session: Mapped[AssessmentSession] = relationship(back_populates="profile")


class BusinessFact(IdMixin, Base):
    __tablename__ = "business_facts"
    __table_args__ = (Index("ix_business_facts_session_field", "session_id", "field_name"),)

    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    field_value: Mapped[Any] = mapped_column(JSONType)
    candidates: Mapped[Any] = mapped_column(JSONType)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(300))
    original_statement: Mapped[str | None] = mapped_column(Text)
    declared_unknown: Mapped[bool] = mapped_column(default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    session: Mapped[AssessmentSession] = relationship(back_populates="facts")


class Document(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "documents"

    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    document_type: Mapped[str] = mapped_column(String(48), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    ocr_result: Mapped[Any] = mapped_column(JSONType)
    confidence: Mapped[float | None] = mapped_column(Float)
    verification_status: Mapped[str] = mapped_column(String(16), nullable=False, default="UNRESOLVED")

    session: Mapped[AssessmentSession] = relationship(back_populates="documents")


class GSTDecisionRecord(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "gst_decisions"

    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    pathway: Mapped[str | None] = mapped_column(String(48))
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    matched_rules: Mapped[Any] = mapped_column(JSONType, nullable=False)
    citations: Mapped[Any] = mapped_column(JSONType, nullable=False)
    decision: Mapped[Any] = mapped_column(JSONType, nullable=False)
    ruleset_version: Mapped[str] = mapped_column(String(32), nullable=False)

    session: Mapped[AssessmentSession] = relationship(back_populates="decisions")


class AuditLog(IdMixin, Base):
    __tablename__ = "audit_logs"

    session_id: Mapped[str | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    input_data: Mapped[Any] = mapped_column(JSONType)
    output_data: Mapped[Any] = mapped_column(JSONType)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
