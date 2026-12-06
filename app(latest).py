"""
EXCELLENT SSMS
Excellent Posterity Academy — Streamlit + Neon PostgreSQL
Production-oriented MVP foundation. Review deployment secrets and test workflows
in a staging database before using with live school records.
"""

import os
import re
import io
import hmac
import json
import time
import secrets
import hashlib
import logging
import smtplib
from datetime import datetime, date, timedelta, timezone
from email.message import EmailMessage
from functools import wraps

import bcrypt
import pandas as pd
import streamlit as st
from sqlalchemy import (
    create_engine, String, Integer, Boolean, Date, DateTime, ForeignKey,
    Text, Numeric, UniqueConstraint, Index, func, select, and_, or_, desc, text
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.units import mm


# ---------------------------------------------------------------------------
# APPLICATION CONFIGURATION
# ---------------------------------------------------------------------------

APP_NAME = "Excellent SSMS"
SCHOOL_NAME = "Excellent Posterity Academy"
SCHOOL_MOTTO = "Excellent Education for tomorrow's leaders"
SCHOOL_ADDRESS = "Behind Jummat Mosque, Along Tarrasa Road, Birnin Kebbi"
SCHOOL_PHONES = "08037980447 | 08060900028"
NAVY = "#0A1F3D"
GOLD = "#D4AF37"
DEFAULT_GRADES = [
    ("A", 70, 100, "Excellent"),
    ("B", 60, 69.99, "Very Good"),
    ("C", 50, 59.99, "Good"),
    ("D", 40, 49.99, "Pass"),
    ("F", 0, 39.99, "Needs Improvement"),
]
CLASSES = [
    "Creche", "Pre-Nursery", "Nursery 1", "Nursery 2", "Nursery 3",
    "Primary 1", "Primary 2", "Primary 3", "Primary 4", "Primary 5", "Primary 6",
    "JSS 1", "JSS 2", "JSS 3", "SS 1", "SS 2", "SS 3",
]
ROLES = ["Proprietor", "Proprietress", "Principal", "Admin", "Accountant", "Teacher", "Parent", "Student"]
PUBLIC_REGISTRATION_ROLES = ["Principal", "Admin", "Accountant", "Teacher", "Parent", "Student"]
STAFF_ID_PREFIX = {"Permanent": "EXCELPED-PER", "Temporary": "EXCELPED-TEMP"}
OWNER_ROLES = {"Proprietor", "Proprietress"}
MANAGEMENT_ROLES = OWNER_ROLES | {"Principal", "Admin"}
ANNOUNCEMENT_ROLES = OWNER_ROLES | {"Principal"}
MESSAGE_RULES = {
    "Proprietor": set(ROLES),
    "Proprietress": set(ROLES),
    "Principal": set(ROLES),
    "Admin": set(ROLES),
    "Accountant": {"Principal", "Proprietor", "Proprietress"},
    "Teacher": {"Principal", "Proprietor", "Proprietress"},
    "Parent": {"Principal", "Proprietor", "Proprietress"},
    "Student": {"Principal", "Proprietor", "Proprietress"},
}

st.set_page_config(page_title=APP_NAME, page_icon="🎓", layout="wide", initial_sidebar_state="expanded")
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("excellent_ssms")


def get_secret(name, default=None):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return os.getenv(name, default)


def db_url():
    value = get_secret("DATABASE_URL")
    if not value:
        return None
    value = str(value).strip()
    if value.startswith("postgres://"):
        value = value.replace("postgres://", "postgresql+psycopg://", 1)
    elif value.startswith("postgresql://"):
        value = value.replace("postgresql://", "postgresql+psycopg://", 1)
    if "sslmode=" not in value:
        value += ("&" if "?" in value else "?") + "sslmode=require"
    return value


DATABASE_URL = db_url()
if not DATABASE_URL:
    st.error("Database connection is not configured. Add DATABASE_URL to Streamlit Cloud Secrets.")
    st.code('DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DB?sslmode=require"')
    st.stop()

try:
    engine = create_engine(
        DATABASE_URL, pool_pre_ping=True, pool_recycle=1800,
        pool_size=5, max_overflow=5, future=True
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
except Exception:
    logger.exception("Database engine initialization failed")
    st.error("The database configuration could not be initialized. Check DATABASE_URL and deployment logs.")
    st.stop()


# ---------------------------------------------------------------------------
# DATABASE MODELS
# ---------------------------------------------------------------------------

class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(40), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    approval_status: Mapped[str] = mapped_column(String(24), default="approved", index=True)
    staff_id: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True, index=True)
    staff_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    staff_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    admission_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class StaffID(Base):
    __tablename__ = "staff_ids"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(20))
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    generated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    claimed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    purpose: Mapped[str] = mapped_column(String(20), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class LoginEvent(Base):
    __tablename__ = "login_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    email_attempted: Mapped[str] = mapped_column(String(254), default="")
    event: Mapped[str] = mapped_column(String(40), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    detail: Mapped[str] = mapped_column(String(250), default="")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(String(60), default="")
    entity_id: Mapped[str] = mapped_column(String(60), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SchoolSetting(Base):
    __tablename__ = "school_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class AcademicSession(Base):
    __tablename__ = "academic_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=False)


class Term(Base):
    __tablename__ = "terms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("academic_sessions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(30))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("session_id", "name", name="uq_term_session_name"),)


class ClassRoom(Base):
    __tablename__ = "classrooms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    level: Mapped[str] = mapped_column(String(20), default="Primary")


class Pupil(Base):
    __tablename__ = "pupils"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admission_no: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), index=True)
    gender: Mapped[str] = mapped_column(String(20), default="")
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"))
    admission_date: Mapped[date] = mapped_column(Date, default=date.today)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class ParentLink(Base):
    __tablename__ = "parent_links"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id", ondelete="CASCADE"), index=True)
    relationship_label: Mapped[str] = mapped_column(String(40), default="Parent")
    __table_args__ = (UniqueConstraint("parent_id", "pupil_id", name="uq_parent_pupil"),)


class StudentLink(Base):
    __tablename__ = "student_links"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id", ondelete="CASCADE"), unique=True)


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class TeacherAssignment(Base):
    __tablename__ = "teacher_assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True)
    __table_args__ = (UniqueConstraint("teacher_id", "classroom_id", "subject_id", name="uq_teacher_assignment"),)


class GradeRule(Base):
    __tablename__ = "grade_rules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    grade: Mapped[str] = mapped_column(String(10))
    minimum: Mapped[float] = mapped_column(Numeric(5, 2))
    maximum: Mapped[float] = mapped_column(Numeric(5, 2))
    description: Mapped[str] = mapped_column(String(100), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (UniqueConstraint("grade", "version", name="uq_grade_version"),)


class Result(Base):
    __tablename__ = "results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id", ondelete="CASCADE"), index=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("terms.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    test_score: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    exam_score: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    total: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    grade: Mapped[str] = mapped_column(String(10), default="")
    grade_version: Mapped[int] = mapped_column(Integer, default=1)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    __table_args__ = (UniqueConstraint("pupil_id", "term_id", "subject_id", name="uq_pupil_term_subject"),)


class Attendance(Base):
    __tablename__ = "attendance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id", ondelete="CASCADE"), index=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    attendance_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(15))
    marked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("pupil_id", "attendance_date", name="uq_pupil_attendance_date"),)


class FeeSchedule(Base):
    __tablename__ = "fee_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("terms.id"), index=True)
    description: Mapped[str] = mapped_column(String(120), default="Tuition")
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    __table_args__ = (UniqueConstraint("classroom_id", "term_id", "description", name="uq_fee_class_term_desc"),)


class PupilCharge(Base):
    __tablename__ = "pupil_charges"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id", ondelete="CASCADE"), index=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("terms.id"), index=True)
    description: Mapped[str] = mapped_column(String(120))
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    __table_args__ = (UniqueConstraint("pupil_id", "term_id", "description", name="uq_charge_pupil_term_desc"),)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    receipt_no: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id"), index=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("terms.id"), index=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    method: Mapped[str] = mapped_column(String(30), default="Cash")
    reference: Mapped[str] = mapped_column(String(100), default="")
    received_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SchoolMessage(Base):
    __tablename__ = "school_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str] = mapped_column(String(160), default="")
    body: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Announcement(Base):
    __tablename__ = "announcements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class TimetableEntry(Base):
    __tablename__ = "timetable_entries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    day_name: Mapped[str] = mapped_column(String(15))
    start_time: Mapped[str] = mapped_column(String(10))
    end_time: Mapped[str] = mapped_column(String(10))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    room: Mapped[str] = mapped_column(String(40), default="")


class StaffAttendance(Base):
    __tablename__ = "staff_attendance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    attendance_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(15))
    marked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("staff_id", "attendance_date", name="uq_staff_attendance_date"),)


class LibraryBook(Base):
    __tablename__ = "library_books"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    author: Mapped[str] = mapped_column(String(120), default="")
    isbn: Mapped[str] = mapped_column(String(40), default="")
    copies_total: Mapped[int] = mapped_column(Integer, default=1)
    copies_available: Mapped[int] = mapped_column(Integer, default=1)


class LibraryLoan(Base):
    __tablename__ = "library_loans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("library_books.id"), index=True)
    borrower_pupil_id: Mapped[int] = mapped_column(ForeignKey("pupils.id"), index=True)
    borrowed_at: Mapped[date] = mapped_column(Date, default=date.today)
    due_date: Mapped[date] = mapped_column(Date)
    returned_at: Mapped[date | None] = mapped_column(Date, nullable=True)


# ---------------------------------------------------------------------------
# INITIALIZATION, SECURITY HELPERS, EMAIL
# ---------------------------------------------------------------------------

def migrate_existing_users_table():
    """Apply safe, additive migrations for columns added after the first deployment.

    SQLAlchemy create_all() creates missing tables but does not add columns to
    tables that already exist. This migration keeps existing user rows intact.
    """
    statements = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS failed_logins INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ NULL",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS approval_status VARCHAR(24) NOT NULL DEFAULT 'approved'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS staff_id VARCHAR(40) NULL",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS staff_type VARCHAR(20) NULL",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS staff_expires_at DATE NULL",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS admission_verified BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS actor_id INTEGER NULL",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS action VARCHAR(100) NOT NULL DEFAULT 'legacy_event'",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS entity_type VARCHAR(60) NOT NULL DEFAULT ''",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS entity_id VARCHAR(60) NOT NULL DEFAULT ''",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS detail TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
        "CREATE SEQUENCE IF NOT EXISTS users_id_seq",
        "ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq')",
        "ALTER SEQUENCE users_id_seq OWNED BY users.id",
        "SELECT setval('users_id_seq', GREATEST(COALESCE((SELECT MAX(id) FROM users), 0) + 1, 1), false)",
        "CREATE SEQUENCE IF NOT EXISTS audit_logs_id_seq",
        "ALTER TABLE audit_logs ALTER COLUMN id SET DEFAULT nextval('audit_logs_id_seq')",
        "ALTER SEQUENCE audit_logs_id_seq OWNED BY audit_logs.id",
        "SELECT setval('audit_logs_id_seq', GREATEST(COALESCE((SELECT MAX(id) FROM audit_logs), 0) + 1, 1), false)",
    ]
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


try:
    # Create tables that do not yet exist, then upgrade the existing users table.
    Base.metadata.create_all(engine)
    migrate_existing_users_table()
except Exception:
    logger.exception("Database schema initialization/migration failed")
    st.error("The database schema could not be initialized. Check DATABASE_URL and the Streamlit app logs.")
    st.stop()


def audit(db, actor_id, action, entity_type="", entity_id="", detail=""):
    db.add(AuditLog(actor_id=actor_id, action=action, entity_type=entity_type,
                    entity_id=str(entity_id or ""), detail=str(detail)[:4000]))


def record_login_event(db, user_id, email, event, detail=""):
    db.add(LoginEvent(user_id=user_id, email_attempted=(email or "")[:254],
                      event=event, detail=detail[:250]))


def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password, stored_hash):
    try:
        return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
    except Exception:
        return False


def token_digest(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def send_email(to_email, subject, body):
    host = get_secret("SMTP_HOST")
    port = int(get_secret("SMTP_PORT", 587))
    username = get_secret("SMTP_USERNAME")
    password = get_secret("SMTP_PASSWORD")
    sender = get_secret("SMTP_FROM_EMAIL", username)
    use_tls = str(get_secret("SMTP_USE_TLS", "true")).lower() in {"true", "1", "yes"}
    if not all([host, username, password, sender]):
        raise RuntimeError("SMTP settings are incomplete in Streamlit Secrets.")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body)
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.ehlo()
        if use_tls:
            server.starttls()
            server.ehlo()
        server.login(username, password)
        server.send_message(msg)


def create_token(db, user, purpose, minutes=30):
    raw = secrets.token_urlsafe(32)
    db.add(AuthToken(
        user_id=user.id, token_hash=token_digest(raw), purpose=purpose,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=minutes)
    ))
    return raw


def issue_email_token(user_id, purpose):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if not user:
            return
        raw = create_token(db, user, purpose)
        db.commit()
        return raw, user.email, user.full_name


def consume_token(db, raw, purpose):
    token = db.scalar(select(AuthToken).where(
        AuthToken.token_hash == token_digest(raw),
        AuthToken.purpose == purpose,
        AuthToken.used_at.is_(None),
        AuthToken.expires_at > datetime.now(timezone.utc)
    ).with_for_update())
    if not token:
        return None
    token.used_at = datetime.now(timezone.utc)
    return db.get(User, token.user_id)


def provision_owner_accounts():
    """Optional secure bootstrap: OWNER_PROPRIETOR_EMAIL/PASSWORD and OWNER_PROPRIETRESS_EMAIL/PASSWORD."""
    owner_configs = [
        ("Proprietor", get_secret("OWNER_PROPRIETOR_NAME", "Proprietor"),
         get_secret("OWNER_PROPRIETOR_EMAIL"), get_secret("OWNER_PROPRIETOR_PASSWORD")),
        ("Proprietress", get_secret("OWNER_PROPRIETRESS_NAME", "Proprietress"),
         get_secret("OWNER_PROPRIETRESS_EMAIL"), get_secret("OWNER_PROPRIETRESS_PASSWORD")),
    ]
    with SessionLocal() as db:
        for role, name, email, password in owner_configs:
            if not email or not password:
                continue
            email = str(email).strip().lower()
            existing = db.scalar(select(User).where(func.lower(User.email) == email))
            if not existing:
                db.add(User(full_name=name, email=email, password_hash=hash_password(str(password)),
                            role=role, active=True, verified=True))
        db.commit()


def seed_defaults():
    with SessionLocal() as db:
        for name in CLASSES:
            if not db.scalar(select(ClassRoom).where(ClassRoom.name == name)):
                level = "Secondary" if name.startswith(("JSS", "SS")) else "Primary"
                db.add(ClassRoom(name=name, active=(level != "Secondary"), level=level))
        if not db.scalar(select(Subject).limit(1)):
            for name in ["English Language", "Mathematics", "Basic Science", "Social Studies",
                         "Computer Studies", "Civic Education", "Agricultural Science",
                         "Creative Arts", "Physical and Health Education"]:
                db.add(Subject(name=name))
        if not db.scalar(select(GradeRule).where(GradeRule.active.is_(True))):
            for grade, low, high, description in DEFAULT_GRADES:
                db.add(GradeRule(grade=grade, minimum=low, maximum=high,
                                 description=description, version=1, active=True))
        defaults = {
            "school_name": SCHOOL_NAME, "school_motto": SCHOOL_MOTTO,
            "school_address": SCHOOL_ADDRESS, "school_phones": SCHOOL_PHONES,
            "established": "September 2024", "secondary_enabled": "false",
            "receipt_prefix": "EPA", "receipt_next_number": "1",
        }
        for key, value in defaults.items():
            if not db.get(SchoolSetting, key):
                db.add(SchoolSetting(key=key, value=value))
        db.commit()


try:
    provision_owner_accounts()
    seed_defaults()
except Exception:
    logger.exception("Default seeding or owner bootstrap failed")
    st.warning("Initial setup needs attention. Check secrets and database logs.")


# ---------------------------------------------------------------------------
# UI STYLES AND SESSION HELPERS
# ---------------------------------------------------------------------------

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {{ font-family: Inter, sans-serif; }}
.stApp {{ background: #f4f7fb; }}
[data-testid="stSidebar"] {{ background: {NAVY}; }}
[data-testid="stSidebar"] * {{ color: #ffffff !important; }}
.hero {{ background: linear-gradient(120deg,{NAVY},#173b63); color:white;
padding:28px 30px; border-radius:18px; margin-bottom:20px; }}
.hero h1 {{ color:white; margin:0; font-size:30px; }}
.hero p {{ color:#e7edf5; margin:7px 0 0 0; }}
.card {{ background:white; border:1px solid #e7ebf1; border-radius:15px;
padding:18px; box-shadow:0 3px 12px rgba(10,31,61,.04); }}
.small-muted {{ color:#68778a; font-size:13px; }}
div.stButton > button {{ border-radius:10px; font-weight:600; }}
h1,h2,h3 {{ color:{NAVY}; }}
</style>
""", unsafe_allow_html=True)


def set_login(user):
    st.session_state["user_id"] = user.id
    st.session_state["user_name"] = user.full_name
    st.session_state["user_role"] = user.role
    st.session_state["authenticated"] = True


def logout():
    uid = st.session_state.get("user_id")
    with SessionLocal() as db:
        record_login_event(db, uid, "", "logout")
        audit(db, uid, "logout", "user", uid, "User logged out")
        db.commit()
    for key in ["user_id", "user_name", "user_role", "authenticated"]:
        st.session_state.pop(key, None)
    st.rerun()


def current_user(db):
    uid = st.session_state.get("user_id")
    if not uid or not st.session_state.get("authenticated"):
        return None
    user = db.get(User, uid)
    if (not user or not user.active or not user.verified
            or user.approval_status != "approved"
            or (user.staff_expires_at and user.staff_expires_at < date.today())):
        if user and user.staff_expires_at and user.staff_expires_at < date.today():
            user.active = False
            user.approval_status = "expired"
            db.commit()
        for key in ["user_id", "user_name", "user_role", "authenticated"]:
            st.session_state.pop(key, None)
        return None
    return user


def require_roles(user, allowed):
    if user.role not in allowed:
        st.error("You do not have permission to access this section.")
        st.stop()


def teacher_class_ids(db, user):
    return set(db.scalars(select(TeacherAssignment.classroom_id).where(
        TeacherAssignment.teacher_id == user.id
    )).all())


def visible_pupil_ids(db, user):
    if user.role in MANAGEMENT_ROLES | {"Accountant"}:
        return None
    if user.role == "Teacher":
        ids = db.scalars(select(Pupil.id).where(Pupil.classroom_id.in_(teacher_class_ids(db, user)))).all()
        return set(ids)
    if user.role == "Parent":
        return set(db.scalars(select(ParentLink.pupil_id).where(ParentLink.parent_id == user.id)).all())
    if user.role == "Student":
        pid = db.scalar(select(StudentLink.pupil_id).where(StudentLink.user_id == user.id))
        return {pid} if pid else set()
    return set()


def get_setting(db, key, default=""):
    item = db.get(SchoolSetting, key)
    return item.value if item else default


def money(value):
    return f"₦{float(value or 0):,.2f}"


def active_terms(db):
    return db.scalars(select(Term).order_by(Term.id.desc())).all()


def term_label(db, term):
    session = db.get(AcademicSession, term.session_id)
    return f"{term.name} — {session.name if session else 'Unknown session'}"


def grade_for(db, score):
    rules = db.scalars(select(GradeRule).where(GradeRule.active.is_(True)).order_by(GradeRule.minimum.desc())).all()
    for rule in rules:
        if float(rule.minimum) <= float(score) <= float(rule.maximum):
            return rule.grade, rule.version
    return "N/A", 1


def pupil_total_for_term(db, pupil_id, term_id):
    return float(db.scalar(select(func.coalesce(func.sum(Result.total), 0)).where(
        Result.pupil_id == pupil_id, Result.term_id == term_id
    )) or 0)


def rank_for_pupil(db, pupil, term_id):
    totals = db.execute(
        select(Result.pupil_id, func.sum(Result.total).label("total"))
        .where(Result.term_id == term_id, Result.classroom_id == pupil.classroom_id)
        .group_by(Result.pupil_id)
        .order_by(desc("total"))
    ).all()
    values = [float(row.total or 0) for row in totals]
    target = next((v for pid, v in totals if pid == pupil.id), None)
    if target is None:
        return None
    return 1 + sum(1 for v in values if v > target)


def generate_receipt_pdf(payment, pupil, term, school_name, address, phones):
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    pdf.setFillColor(colors.HexColor(NAVY))
    pdf.rect(0, height - 48*mm, width, 48*mm, fill=1, stroke=0)
    pdf.setFillColor(colors.HexColor(GOLD))
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(22*mm, height - 20*mm, school_name)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(22*mm, height - 28*mm, address)
    pdf.drawString(22*mm, height - 34*mm, phones)
    pdf.setFillColor(colors.HexColor(NAVY))
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(22*mm, height - 68*mm, "OFFICIAL PAYMENT RECEIPT")
    pdf.setFont("Helvetica", 11)
    lines = [
        ("Receipt Number", payment.receipt_no),
        ("Date", payment.paid_at.strftime("%d %B %Y %H:%M")),
        ("Pupil", pupil.full_name),
        ("Admission Number", pupil.admission_no),
        ("Term", term.name),
        ("Amount Received", money(payment.amount)),
        ("Payment Method", payment.method),
        ("Reference", payment.reference or "—"),
    ]
    y = height - 86*mm
    for label, value in lines:
        pdf.setFillColor(colors.HexColor("#526174"))
        pdf.drawString(24*mm, y, label)
        pdf.setFillColor(colors.HexColor(NAVY))
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(83*mm, y, str(value))
        pdf.setFont("Helvetica", 11)
        y -= 13*mm
    pdf.setStrokeColor(colors.HexColor(GOLD))
    pdf.line(22*mm, y - 5*mm, width - 22*mm, y - 5*mm)
    pdf.setFont("Helvetica-Oblique", 10)
    pdf.drawString(22*mm, y - 16*mm, "Thank you. Please keep this receipt for your records.")
    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# AUTHENTICATION
# ---------------------------------------------------------------------------

def auth_screen():
    st.markdown(f"""
    <div class="hero">
      <h1>🎓 {APP_NAME}</h1>
      <p>{SCHOOL_NAME} · {SCHOOL_MOTTO}</p>
      <p>Secure school access for management, teachers, parents and students.</p>
    </div>""", unsafe_allow_html=True)
    login_tab, register_tab, verify_tab, forgot_tab, reset_tab = st.tabs(
        ["Sign in", "Create account", "Verify email", "Forgot password", "Reset password"]
    )

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email address").strip().lower()
            password = st.text_input("Password", type="password")
            submit = st.form_submit_button("Sign in", use_container_width=True)
        if submit:
            with SessionLocal() as db:
                user = db.scalar(select(User).where(func.lower(User.email) == email))
                now = datetime.now(timezone.utc)
                if not user or not verify_password(password, user.password_hash):
                    record_login_event(db, user.id if user else None, email, "failed_login")
                    if user:
                        user.failed_logins = (user.failed_logins or 0) + 1
                        if user.failed_logins >= 5:
                            user.locked_until = now + timedelta(minutes=15)
                    db.commit()
                    st.error("Sign-in failed. Check your details or try again later.")
                elif user.locked_until and user.locked_until > now:
                    record_login_event(db, user.id, email, "blocked_login", "Account temporarily locked")
                    db.commit()
                    st.error("This account is temporarily locked. Try again later.")
                elif not user.active:
                    st.error("This account is currently inactive. Contact school administration.")
                elif user.approval_status != "approved":
                    st.error("Your account is awaiting management approval or has been rejected.")
                elif user.staff_expires_at and user.staff_expires_at < date.today():
                    user.active = False
                    user.approval_status = "expired"
                    audit(db, user.id, "temporary_staff_expired", "user", user.id, user.staff_id or "")
                    db.commit()
                    st.error("Your temporary appointment has expired. Contact the school.")
                elif not user.verified:
                    st.warning("Please verify your email address before signing in.")
                else:
                    user.failed_logins = 0
                    user.locked_until = None
                    record_login_event(db, user.id, email, "successful_login")
                    audit(db, user.id, "login", "user", user.id)
                    db.commit()
                    set_login(user)
                    st.rerun()

    with register_tab:
        st.info("Choose your school role. Proprietor and Proprietress accounts are privately provisioned and cannot be created through public registration.")
        with st.form("register_form"):
            name = st.text_input("Full name")
            reg_email = st.text_input("Email address").strip().lower()
            phone = st.text_input("Phone number")
            role = st.selectbox("Account type", PUBLIC_REGISTRATION_ROLES)
            staff_code = st.text_input("Staff ID (required for Principal, Admin, Accountant and Teacher)")
            admission_code = ""  # Collected in the restricted Student Portal activation step after email verification.
            reg_password = st.text_input("Create password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            register = st.form_submit_button("Create account", use_container_width=True)
        if register:
            if not name.strip() or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", reg_email):
                st.error("Enter a valid name and email address.")
            elif len(reg_password) < 12 or reg_password != confirm:
                st.error("Passwords must match and contain at least 12 characters.")
            elif role in {"Principal", "Teacher"} and not staff_code.strip():
                st.error("A staff ID issued by school management is required.")
            else:
                with SessionLocal() as db:
                    exists = db.scalar(select(User).where(func.lower(User.email) == reg_email))
                    if exists:
                        st.error("Unable to create this account with the supplied details.")
                    else:
                        staff_record = None
                        pupil_record = None
                        if role in {"Principal", "Teacher"}:
                            staff_record = db.scalar(select(StaffID).where(
                                StaffID.code == staff_code.strip().upper(),
                                StaffID.active.is_(True), StaffID.claimed_by.is_(None)))
                            if not staff_record or (staff_record.expires_at and staff_record.expires_at < date.today()):
                                st.error("Staff ID is invalid, already claimed, inactive or expired.")
                                st.stop()
                        user = User(full_name=name.strip(), email=reg_email, phone=phone.strip(),
                                    password_hash=hash_password(reg_password), role=role,
                                    active=True, verified=False,
                                    approval_status="pending" if role in {"Principal", "Admin", "Accountant", "Teacher"} else "approved",
                                    staff_id=staff_record.code if staff_record else None,
                                    staff_type=staff_record.category if staff_record else None,
                                    staff_expires_at=staff_record.expires_at if staff_record else None,
                                    admission_verified=False)
                        db.add(user)
                        db.flush()
                        if staff_record:
                            staff_record.claimed_by = user.id
                        raw = create_token(db, user, "verify", 30)
                        audit(db, user.id, "account_created", "user", user.id, role)
                        db.commit()
                        try:
                            send_email(reg_email, "Verify your Excellent SSMS account",
                                       f"Hello {name},\n\nYour verification code is:\n{raw}\n\nIt expires in 30 minutes and can only be used once.")
                            st.success("Account created. Check your email for the verification code.")
                        except Exception:
                            logger.exception("Verification email could not be sent")
                            st.error("Account created but email delivery failed. Ask the school administrator to check SMTP settings.")

    with verify_tab:
        with st.form("verify_form"):
            verify_email = st.text_input("Registered email").strip().lower()
            verify_code = st.text_input("Verification code")
            verify_submit = st.form_submit_button("Verify email")
        if verify_submit:
            with SessionLocal() as db:
                user = consume_token(db, verify_code.strip(), "verify")
                if user and user.email.lower() == verify_email:
                    user.verified = True
                    audit(db, user.id, "email_verified", "user", user.id)
                    record_login_event(db, user.id, user.email, "email_verified")
                    db.commit()
                    st.success("Email verified. You can now sign in.")
                else:
                    db.rollback()
                    st.error("The code is invalid, expired or already used.")

    with forgot_tab:
        with st.form("forgot_form"):
            forgot_email = st.text_input("Account email").strip().lower()
            forgot_submit = st.form_submit_button("Send reset instructions")
        if forgot_submit:
            with SessionLocal() as db:
                user = db.scalar(select(User).where(func.lower(User.email) == forgot_email))
                if user and user.active and user.verified:
                    raw = create_token(db, user, "reset", 30)
                    db.commit()
                    try:
                        send_email(user.email, "Excellent SSMS password reset",
                                   f"Hello {user.full_name},\n\nYour password reset code is:\n{raw}\n\nIt expires in 30 minutes and can only be used once. If you did not request this, ignore this email.")
                    except Exception:
                        logger.exception("Password reset email failed")
                st.success("If an eligible account exists, reset instructions will be sent.")

    with reset_tab:
        with st.form("reset_form"):
            reset_email = st.text_input("Registered email").strip().lower()
            reset_code = st.text_input("Password reset code")
            new_password = st.text_input("New password", type="password")
            confirm_new = st.text_input("Confirm new password", type="password")
            reset_submit = st.form_submit_button("Change password")
        if reset_submit:
            if len(new_password) < 12 or new_password != confirm_new:
                st.error("Passwords must match and contain at least 12 characters.")
            else:
                with SessionLocal() as db:
                    user = consume_token(db, reset_code.strip(), "reset")
                    if user and user.email.lower() == reset_email:
                        user.password_hash = hash_password(new_password)
                        user.failed_logins = 0
                        user.locked_until = None
                        audit(db, user.id, "password_reset", "user", user.id)
                        record_login_event(db, user.id, user.email, "password_reset")
                        db.commit()
                        st.success("Password changed. Sign in with your new password.")
                    else:
                        db.rollback()
                        st.error("The reset code is invalid, expired or already used.")


# ---------------------------------------------------------------------------
# PORTAL COMPONENTS
# ---------------------------------------------------------------------------

def dashboard_header(user):
    st.markdown(f"""
    <div class="hero">
      <h1>Welcome, {user.full_name.split()[0]} 👋</h1>
      <p>{user.role} Portal · {SCHOOL_NAME}</p>
      <p>{SCHOOL_MOTTO}</p>
    </div>""", unsafe_allow_html=True)


def render_overview(db, user):
    dashboard_header(user)
    pupils = db.scalar(select(func.count(Pupil.id)).where(Pupil.active.is_(True))) or 0
    staff = db.scalar(select(func.count(User.id)).where(User.role.in_(["Principal", "Admin", "Accountant", "Teacher"]), User.active.is_(True))) or 0
    payments = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0))) or 0
    messages = db.scalar(select(func.count(SchoolMessage.id)).where(
        SchoolMessage.recipient_id == user.id, SchoolMessage.read_at.is_(None))) or 0
    if user.role in MANAGEMENT_ROLES | {"Accountant"}:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Active pupils", pupils)
        c2.metric("Staff accounts", staff)
        c3.metric("Payments recorded", money(payments))
        c4.metric("Unread messages", messages)
    else:
        c1, c2 = st.columns(2)
        c1.metric("Unread messages", messages)
        c2.metric("Your role", user.role)
    st.subheader("School updates")
    announcements = db.scalars(select(Announcement).where(Announcement.active.is_(True)).order_by(desc(Announcement.published_at)).limit(5)).all()
    if not announcements:
        st.info("There are no announcements yet.")
    for item in announcements:
        with st.container(border=True):
            st.markdown(f"**{item.title}**")
            st.write(item.body)
            st.caption(item.published_at.strftime("%d %b %Y, %I:%M %p"))


def page_pupils(db, user):
    require_roles(user, MANAGEMENT_ROLES | {"Teacher"})
    st.header("Pupil Management")
    if user.role in MANAGEMENT_ROLES:
        with st.expander("Register a pupil", expanded=False):
            classes = db.scalars(select(ClassRoom).where(ClassRoom.active.is_(True)).order_by(ClassRoom.id)).all()
            with st.form("new_pupil"):
                a, b = st.columns(2)
                name = a.text_input("Pupil full name")
                admission = b.text_input("Admission number (e.g. EPA/26/001)")
                gender = a.selectbox("Gender", ["", "Female", "Male"])
                class_name = b.selectbox("Class", [c.name for c in classes])
                dob = a.date_input("Date of birth", value=None)
                notes = st.text_area("Notes")
                save = st.form_submit_button("Register pupil")
            if save:
                if not name.strip() or not admission.strip():
                    st.error("Name and admission number are required.")
                else:
                    try:
                        classroom = next(c for c in classes if c.name == class_name)
                        pupil = Pupil(admission_no=admission.strip().upper(), full_name=name.strip(),
                                      gender=gender, date_of_birth=dob if isinstance(dob, date) else None,
                                      classroom_id=classroom.id, notes=notes)
                        db.add(pupil)
                        db.flush()
                        audit(db, user.id, "pupil_registered", "pupil", pupil.id, admission)
                        db.commit()
                        st.success("Pupil registered.")
                        st.rerun()
                    except IntegrityError:
                        db.rollback()
                        st.error("That admission number is already in use.")
    ids = visible_pupil_ids(db, user)
    query = select(Pupil, ClassRoom).join(ClassRoom, Pupil.classroom_id == ClassRoom.id).where(Pupil.active.is_(True))
    if ids is not None:
        query = query.where(Pupil.id.in_(ids)) if ids else query.where(Pupil.id == -1)
    rows = db.execute(query.order_by(ClassRoom.name, Pupil.full_name)).all()
    st.dataframe([{"Admission No.": p.admission_no, "Pupil": p.full_name, "Class": c.name, "Gender": p.gender}
                  for p, c in rows], use_container_width=True, hide_index=True)
    if user.role in MANAGEMENT_ROLES and rows:
        with st.expander("Deactivate a pupil"):
            choice = st.selectbox("Select pupil", rows, format_func=lambda x: f"{x[0].admission_no} — {x[0].full_name}")
            if st.button("Deactivate selected pupil"):
                choice[0].active = False
                audit(db, user.id, "pupil_deactivated", "pupil", choice[0].id)
                db.commit()
                st.success("Pupil deactivated.")
                st.rerun()


def page_academics(db, user):
    require_roles(user, MANAGEMENT_ROLES)
    st.header("Academic Sessions & Terms")
    with st.expander("Create academic session"):
        with st.form("session_form"):
            name = st.text_input("Session name", placeholder="2026/2027")
            a, b = st.columns(2)
            start = a.date_input("Session start", value=date.today())
            end = b.date_input("Session end", value=date.today() + timedelta(days=300))
            make_active = st.checkbox("Set as active session")
            save = st.form_submit_button("Save session")
        if save:
            if not name.strip() or end <= start:
                st.error("Enter a session name and a valid date range.")
            elif db.scalar(select(AcademicSession).where(AcademicSession.name == name.strip())):
                st.error("That session already exists.")
            else:
                if make_active:
                    for s in db.scalars(select(AcademicSession)).all():
                        s.active = False
                db.add(AcademicSession(name=name.strip(), start_date=start, end_date=end, active=make_active))
                audit(db, user.id, "academic_session_created", "session", name, f"{start} to {end}")
                db.commit()
                st.success("Academic session saved.")
                st.rerun()
    sessions = db.scalars(select(AcademicSession).order_by(desc(AcademicSession.id))).all()
    for session in sessions:
        with st.expander(f"{session.name} {'(Active)' if session.active else ''}"):
            terms = db.scalars(select(Term).where(Term.session_id == session.id)).all()
            st.write(f"{session.start_date} to {session.end_date}")
            for term in terms:
                st.write(f"• {term.name}: {term.start_date} to {term.end_date}" + (" — Active" if term.active else ""))
            with st.form(f"term_{session.id}"):
                term_name = st.selectbox("Term", ["First Term", "Second Term", "Third Term"])
                a, b = st.columns(2)
                tstart = a.date_input("Term start", value=session.start_date, key=f"ts{session.id}")
                tend = b.date_input("Term end", value=session.end_date, key=f"te{session.id}")
                term_active = st.checkbox("Set this term as active", key=f"ta{session.id}")
                add_term = st.form_submit_button("Save term")
            if add_term:
                if tend <= tstart or tstart < session.start_date or tend > session.end_date:
                    st.error("Term dates must fall within the session dates.")
                else:
                    existing = db.scalar(select(Term).where(Term.session_id == session.id, Term.name == term_name))
                    if existing:
                        existing.start_date, existing.end_date = tstart, tend
                        existing.active = term_active
                        target = existing
                    else:
                        target = Term(session_id=session.id, name=term_name, start_date=tstart, end_date=tend, active=term_active)
                        db.add(target)
                    if term_active:
                        for t in db.scalars(select(Term).where(Term.session_id == session.id)).all():
                            if t is not target:
                                t.active = False
                        for s in sessions:
                            if s.id != session.id:
                                s.active = False
                        session.active = True
                    audit(db, user.id, "term_saved", "term", term_name, session.name)
                    db.commit()
                    st.success("Term saved.")
                    st.rerun()


def page_grades(db, user):
    require_roles(user, OWNER_ROLES | {"Principal"})
    st.header("Grade Management")
    st.info("The Principal can add, edit or remove grade categories. Published ranges are applied automatically to scores.")
    current = db.scalars(select(GradeRule).where(GradeRule.active.is_(True)).order_by(GradeRule.minimum)).all()
    st.dataframe([{"Grade": r.grade, "Minimum": float(r.minimum), "Maximum": float(r.maximum),
                   "Description": r.description, "Version": r.version} for r in current],
                 use_container_width=True, hide_index=True)

    with st.expander("Configure and publish grading scale"):
        st.caption("Choose how many grade categories you need (2–10), then define each category. Ranges must cover 0–100 without gaps or overlaps.")
        count = st.number_input("Number of grade categories", min_value=2, max_value=10,
                                value=max(2, min(10, len(current) or 5)), step=1)
        rows = []
        defaults = [(r.grade, float(r.minimum), float(r.maximum), r.description) for r in current]
        if not defaults:
            defaults = list(DEFAULT_GRADES)
        fallback = list(DEFAULT_GRADES)
        for i in range(int(count)):
            if i < len(defaults):
                grade, low, high, desc_text = defaults[i]
            else:
                grade, low, high, desc_text = (f"G{i+1}", 0.0, 100.0, "Custom grade")
            if i >= len(current) and i >= len(fallback):
                low, high = 0.0, 100.0
            st.markdown(f"**Grade category {i+1}**")
            c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
            g = c1.text_input("Grade label", value=str(grade), key=f"grade_dynamic_{i}")
            lo = c2.number_input("Minimum score", min_value=0.0, max_value=100.0,
                                 value=float(low), key=f"grade_low_dynamic_{i}")
            hi = c3.number_input("Maximum score", min_value=0.0, max_value=100.0,
                                 value=float(high), key=f"grade_high_dynamic_{i}")
            de = c4.text_input("Description", value=str(desc_text), key=f"grade_desc_dynamic_{i}")
            rows.append((g.strip().upper(), lo, hi, de.strip()))

        if st.button("Validate and publish grading scale", type="primary"):
            valid_labels = all(g and len(g) <= 10 for g, _, _, _ in rows)
            unique_labels = len({g for g, _, _, _ in rows}) == len(rows)
            valid_ranges = all(0 <= lo <= hi <= 100 for _, lo, hi, _ in rows)
            ordered = sorted(rows, key=lambda x: x[1])
            no_overlap = all(ordered[i][2] < ordered[i+1][1] for i in range(len(ordered)-1))
            covers = bool(ordered) and abs(ordered[0][1]) < 0.001 and abs(ordered[-1][2] - 100) < 0.001
            contiguous = all(abs(ordered[i][2] + 0.01 - ordered[i+1][1]) < 0.011
                             for i in range(len(ordered)-1))
            if not (valid_labels and unique_labels and valid_ranges and no_overlap and covers and contiguous):
                st.error("Invalid scale. Use unique grade labels and valid, non-overlapping, contiguous ranges covering 0–100.")
            else:
                old_version = max([r.version for r in current], default=0)
                new_version = old_version + 1
                for rule in current:
                    rule.active = False
                for grade, low, high, description in rows:
                    db.add(GradeRule(grade=grade, minimum=low, maximum=high,
                                     description=description, active=True, version=new_version))
                audit(db, user.id, "grading_scale_published", "grade_rules", new_version,
                      json.dumps([{"grade": g, "min": lo, "max": hi} for g, lo, hi, _ in rows]))
                db.commit()
                st.success(f"Grading scale version {new_version} published.")
                st.rerun()


def page_subjects_assignments(db, user):
    require_roles(user, MANAGEMENT_ROLES)
    st.header("Subjects & Teacher Assignments")
    with st.expander("Add subject"):
        with st.form("subject_form"):
            name = st.text_input("Subject name")
            add = st.form_submit_button("Add subject")
        if add and name.strip():
            if db.scalar(select(Subject).where(func.lower(Subject.name) == name.strip().lower())):
                st.error("Subject already exists.")
            else:
                db.add(Subject(name=name.strip()))
                audit(db, user.id, "subject_created", "subject", name)
                db.commit()
                st.success("Subject added.")
                st.rerun()
    with st.expander("Assign teacher to class and subject"):
        teachers = db.scalars(select(User).where(User.role == "Teacher", User.active.is_(True), User.verified.is_(True))).all()
        classes = db.scalars(select(ClassRoom).where(ClassRoom.active.is_(True))).all()
        subjects = db.scalars(select(Subject).where(Subject.active.is_(True))).all()
        if teachers and classes and subjects:
            with st.form("assign_form"):
                teacher = st.selectbox("Teacher", teachers, format_func=lambda x: f"{x.full_name} ({x.email})")
                classroom = st.selectbox("Class", classes, format_func=lambda x: x.name)
                subject = st.selectbox("Subject", subjects, format_func=lambda x: x.name)
                assign = st.form_submit_button("Save assignment")
            if assign:
                exists = db.scalar(select(TeacherAssignment).where(
                    TeacherAssignment.teacher_id == teacher.id,
                    TeacherAssignment.classroom_id == classroom.id,
                    TeacherAssignment.subject_id == subject.id))
                if not exists:
                    db.add(TeacherAssignment(teacher_id=teacher.id, classroom_id=classroom.id, subject_id=subject.id))
                    audit(db, user.id, "teacher_assigned", "teacher_assignment", teacher.id,
                          f"{classroom.name} / {subject.name}")
                    db.commit()
                st.success("Assignment saved.")
                st.rerun()
        else:
            st.info("Create verified teacher accounts, active classes and subjects first.")
    assignments = db.execute(select(TeacherAssignment, User, ClassRoom, Subject)
                              .join(User, User.id == TeacherAssignment.teacher_id)
                              .join(ClassRoom, ClassRoom.id == TeacherAssignment.classroom_id)
                              .join(Subject, Subject.id == TeacherAssignment.subject_id)).all()
    st.dataframe([{"Teacher": u.full_name, "Class": c.name, "Subject": s.name} for _,u,c,s in assignments],
                 use_container_width=True, hide_index=True)


def page_results(db, user):
    require_roles(user, MANAGEMENT_ROLES | {"Teacher"})
    st.header("Assessment & Results")
    terms = active_terms(db)
    if not terms:
        st.warning("Create an academic session and term first.")
        return
    term = st.selectbox("Academic term", terms, format_func=lambda x: term_label(db, x))
    if user.role == "Teacher":
        assignments = db.execute(select(TeacherAssignment, ClassRoom, Subject)
                                  .join(ClassRoom, ClassRoom.id == TeacherAssignment.classroom_id)
                                  .join(Subject, Subject.id == TeacherAssignment.subject_id)
                                  .where(TeacherAssignment.teacher_id == user.id)).all()
        if not assignments:
            st.info("No class/subject assignments are linked to your account.")
            return
        assignment = st.selectbox("Assigned class and subject", assignments,
                                  format_func=lambda x: f"{x[1].name} — {x[2].name}")
        classroom, subject = assignment[1], assignment[2]
    else:
        classes = db.scalars(select(ClassRoom).where(ClassRoom.active.is_(True))).all()
        subjects = db.scalars(select(Subject).where(Subject.active.is_(True))).all()
        if not classes or not subjects:
            st.info("Create classes and subjects first.")
            return
        classroom = st.selectbox("Class", classes, format_func=lambda x: x.name)
        subject = st.selectbox("Subject", subjects, format_func=lambda x: x.name)
    pupils = db.scalars(select(Pupil).where(Pupil.classroom_id == classroom.id, Pupil.active.is_(True)).order_by(Pupil.full_name)).all()
    if not pupils:
        st.info("No active pupils are registered in this class.")
        return
    pupil = st.selectbox("Pupil", pupils, format_func=lambda x: f"{x.full_name} — {x.admission_no}")
    existing = db.scalar(select(Result).where(Result.pupil_id == pupil.id, Result.term_id == term.id, Result.subject_id == subject.id))
    with st.form("score_form"):
        a, b = st.columns(2)
        test = a.number_input("Continuous assessment / 20", min_value=0.0, max_value=20.0,
                              value=float(existing.test_score) if existing else 0.0, step=0.5)
        exam = b.number_input("Examination / 80", min_value=0.0, max_value=80.0,
                              value=float(existing.exam_score) if existing else 0.0, step=0.5)
        save = st.form_submit_button("Save scores")
    if save:
        total = round(test + exam, 2)
        grade, version = grade_for(db, total)
        if existing:
            existing.test_score, existing.exam_score = test, exam
            existing.total, existing.grade, existing.grade_version = total, grade, version
            existing.teacher_id = user.id
            existing.updated_at = datetime.now(timezone.utc)
            result = existing
        else:
            result = Result(pupil_id=pupil.id, classroom_id=classroom.id, term_id=term.id,
                            subject_id=subject.id, test_score=test, exam_score=exam,
                            total=total, grade=grade, grade_version=version, teacher_id=user.id)
            db.add(result)
        audit(db, user.id, "result_saved", "result", result.id or "new",
              f"{pupil.admission_no}; {subject.name}; {total}; {grade}")
        db.commit()
        st.success(f"Saved. Total: {total:.2f}/100 · Grade: {grade}")
        st.rerun()
    st.subheader("Class results")
    result_rows = db.execute(select(Result, Pupil, Subject)
                             .join(Pupil, Pupil.id == Result.pupil_id)
                             .join(Subject, Subject.id == Result.subject_id)
                             .where(Result.classroom_id == classroom.id, Result.term_id == term.id)
                             .order_by(Pupil.full_name, Subject.name)).all()
    st.dataframe([{"Pupil": p.full_name, "Subject": s.name, "Test": float(r.test_score),
                   "Exam": float(r.exam_score), "Total": float(r.total), "Grade": r.grade}
                  for r,p,s in result_rows], use_container_width=True, hide_index=True)


def page_report_cards(db, user):
    require_roles(user, MANAGEMENT_ROLES | {"Teacher", "Parent", "Student"})
    st.header("Report Cards")
    ids = visible_pupil_ids(db, user)
    if user.role in {"Parent", "Student"}:
        pupil_rows = db.scalars(select(Pupil).where(Pupil.id.in_(ids) if ids else Pupil.id == -1)).all()
    elif user.role == "Teacher":
        pupil_rows = db.scalars(select(Pupil).where(Pupil.id.in_(ids) if ids else Pupil.id == -1)).all()
    else:
        pupil_rows = db.scalars(select(Pupil).where(Pupil.active.is_(True))).all()
    if not pupil_rows:
        st.info("No linked pupils are available.")
        return
    pupil = st.selectbox("Pupil", pupil_rows, format_func=lambda x: f"{x.full_name} — {x.admission_no}")
    terms = active_terms(db)
    if not terms:
        st.info("No academic terms have been created.")
        return
    term = st.selectbox("Term", terms, format_func=lambda x: term_label(db, x))
    rows = db.execute(select(Result, Subject).join(Subject, Subject.id == Result.subject_id)
                      .where(Result.pupil_id == pupil.id, Result.term_id == term.id)
                      .order_by(Subject.name)).all()
    if not rows:
        st.info("No results have been entered for this pupil and term.")
        return
    total = sum(float(r.total) for r, _ in rows)
    average = total / len(rows)
    position = rank_for_pupil(db, pupil, term.id)
    st.metric("Average score", f"{average:.2f}%")
    st.metric("Class position", f"{position}{'th' if position not in (1,2,3) else ['st','nd','rd'][position-1]}" if position else "Not ranked")
    st.dataframe([{"Subject": s.name, "Test / 20": float(r.test_score), "Exam / 80": float(r.exam_score),
                   "Total / 100": float(r.total), "Grade": r.grade} for r,s in rows],
                 use_container_width=True, hide_index=True)
    if st.button("Generate report card PDF"):
        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4)
        width, height = A4
        pdf.setFillColor(colors.HexColor(NAVY))
        pdf.rect(0, height-42*mm, width, 42*mm, fill=1, stroke=0)
        pdf.setFillColor(colors.HexColor(GOLD))
        pdf.setFont("Helvetica-Bold", 18)
        pdf.drawString(20*mm, height-18*mm, get_setting(db, "school_name", SCHOOL_NAME))
        pdf.setFillColor(colors.white)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(20*mm, height-27*mm, get_setting(db, "school_motto", SCHOOL_MOTTO))
        pdf.setFillColor(colors.HexColor(NAVY))
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(20*mm, height-58*mm, "PUPIL REPORT CARD")
        pdf.setFont("Helvetica", 10)
        pdf.drawString(20*mm, height-68*mm, f"Pupil: {pupil.full_name}   Admission No: {pupil.admission_no}")
        classroom = db.get(ClassRoom, pupil.classroom_id)
        pdf.drawString(20*mm, height-76*mm, f"Class: {classroom.name if classroom else ''}   Term: {term_label(db, term)}")
        y = height-94*mm
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(20*mm, y, "SUBJECT")
        pdf.drawString(105*mm, y, "TEST")
        pdf.drawString(125*mm, y, "EXAM")
        pdf.drawString(145*mm, y, "TOTAL")
        pdf.drawString(170*mm, y, "GRADE")
        y -= 8*mm
        pdf.setFont("Helvetica", 9)
        for r, s in rows:
            pdf.drawString(20*mm, y, s.name[:40])
            pdf.drawRightString(119*mm, y, f"{float(r.test_score):.1f}")
            pdf.drawRightString(139*mm, y, f"{float(r.exam_score):.1f}")
            pdf.drawRightString(160*mm, y, f"{float(r.total):.1f}")
            pdf.drawString(170*mm, y, r.grade)
            y -= 7*mm
            if y < 35*mm:
                pdf.showPage()
                y = height-25*mm
        y -= 8*mm
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(20*mm, y, f"Average: {average:.2f}%")
        pdf.drawString(90*mm, y, f"Position: {position or 'N/A'}")
        pdf.save()
        st.download_button("Download report card", buffer.getvalue(),
                           f"report_{pupil.admission_no}_{term.id}.pdf", "application/pdf")


def page_attendance(db, user):
    require_roles(user, MANAGEMENT_ROLES | {"Teacher"})
    st.header("Pupil Attendance")
    if user.role == "Teacher":
        class_ids = teacher_class_ids(db, user)
        classes = db.scalars(select(ClassRoom).where(ClassRoom.id.in_(class_ids))).all() if class_ids else []
    else:
        classes = db.scalars(select(ClassRoom).where(ClassRoom.active.is_(True))).all()
    if not classes:
        st.info("No assigned classes.")
        return
    classroom = st.selectbox("Class", classes, format_func=lambda x: x.name)
    day = st.date_input("Attendance date", value=date.today())
    pupils = db.scalars(select(Pupil).where(Pupil.classroom_id == classroom.id, Pupil.active.is_(True)).order_by(Pupil.full_name)).all()
    for pupil in pupils:
        existing = db.scalar(select(Attendance).where(Attendance.pupil_id == pupil.id, Attendance.attendance_date == day))
        c1, c2 = st.columns([3, 2])
        c1.write(f"{pupil.full_name} ({pupil.admission_no})")
        selected = c2.selectbox("Status", ["Present", "Absent", "Late"],
                                index=["Present","Absent","Late"].index(existing.status) if existing else 0,
                                key=f"att_{pupil.id}_{day}")
        if st.button("Save", key=f"saveatt_{pupil.id}_{day}"):
            if existing:
                existing.status = selected
                existing.marked_by = user.id
            else:
                db.add(Attendance(pupil_id=pupil.id, classroom_id=classroom.id,
                                  attendance_date=day, status=selected, marked_by=user.id))
            audit(db, user.id, "attendance_saved", "pupil", pupil.id, f"{day}: {selected}")
            db.commit()
            st.toast(f"Saved attendance for {pupil.full_name}")


def page_fees(db, user):
    require_roles(user, MANAGEMENT_ROLES | {"Accountant", "Parent", "Student"})
    st.header("School Fees & Payments")
    ids = visible_pupil_ids(db, user)
    if user.role in {"Parent", "Student"}:
        pupils = db.scalars(select(Pupil).where(Pupil.id.in_(ids) if ids else Pupil.id == -1)).all()
    else:
        pupils = db.scalars(select(Pupil).where(Pupil.active.is_(True)).order_by(Pupil.full_name)).all()
    if not pupils:
        st.info("No linked pupils are available.")
        return
    pupil = st.selectbox("Pupil", pupils, format_func=lambda x: f"{x.full_name} — {x.admission_no}")
    terms = active_terms(db)
    if not terms:
        st.info("Create a term before recording fees.")
        return
    term = st.selectbox("Term", terms, format_func=lambda x: term_label(db, x))
    charges = db.scalars(select(PupilCharge).where(PupilCharge.pupil_id == pupil.id, PupilCharge.term_id == term.id)).all()
    if user.role in MANAGEMENT_ROLES | {"Accountant"}:
        with st.expander("Add or update pupil charge"):
            with st.form("charge_form"):
                desc_text = st.text_input("Charge description", value="Tuition")
                amount = st.number_input("Amount (₦)", min_value=0.0, value=0.0, step=500.0)
                save_charge = st.form_submit_button("Save charge")
            if save_charge:
                charge = db.scalar(select(PupilCharge).where(
                    PupilCharge.pupil_id == pupil.id, PupilCharge.term_id == term.id,
                    PupilCharge.description == desc_text.strip()))
                if charge:
                    charge.amount = amount
                else:
                    db.add(PupilCharge(pupil_id=pupil.id, term_id=term.id,
                                       description=desc_text.strip(), amount=amount))
                audit(db, user.id, "pupil_charge_saved", "pupil", pupil.id, f"{desc_text}: {amount}")
                db.commit()
                st.success("Charge saved.")
                st.rerun()
    charged = sum(float(c.amount) for c in charges)
    paid = float(db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.pupil_id == pupil.id, Payment.term_id == term.id)) or 0)
    st.metric("Total charges", money(charged))
    st.metric("Total paid", money(paid))
    st.metric("Outstanding balance", money(charged - paid))
    if user.role in MANAGEMENT_ROLES | {"Accountant"}:
        with st.expander("Record payment"):
            with st.form("payment_form"):
                amount = st.number_input("Amount received (₦)", min_value=0.01, value=1000.0, step=500.0)
                method = st.selectbox("Payment method", ["Cash", "Bank transfer", "POS", "Other"])
                reference = st.text_input("Transaction reference (optional)")
                record = st.form_submit_button("Record payment")
            if record:
                prefix = get_setting(db, "receipt_prefix", "EPA")
                next_no = int(get_setting(db, "receipt_next_number", "1"))
                receipt = f"{prefix}-{date.today().year}-{next_no:06d}"
                # Serialize receipt counter updates by locking its settings row.
                setting = db.scalar(select(SchoolSetting).where(SchoolSetting.key == "receipt_next_number").with_for_update())
                if setting:
                    next_no = int(setting.value)
                    receipt = f"{prefix}-{date.today().year}-{next_no:06d}"
                    setting.value = str(next_no + 1)
                else:
                    db.add(SchoolSetting(key="receipt_next_number", value=str(next_no + 1)))
                payment = Payment(receipt_no=receipt, pupil_id=pupil.id, term_id=term.id,
                                  amount=amount, method=method, reference=reference,
                                  received_by=user.id)
                db.add(payment)
                db.flush()
                audit(db, user.id, "payment_recorded", "payment", payment.id,
                      f"{receipt}; {pupil.admission_no}; {amount}")
                db.commit()
                st.success(f"Payment recorded. Receipt: {receipt}")
                st.rerun()
    payments = db.scalars(select(Payment).where(Payment.pupil_id == pupil.id, Payment.term_id == term.id).order_by(desc(Payment.paid_at))).all()
    for payment in payments:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.write(f"**{payment.receipt_no}** · {money(payment.amount)} · {payment.method}")
            c1.caption(payment.paid_at.strftime("%d %b %Y, %I:%M %p"))
            if c2.button("Receipt PDF", key=f"receipt_{payment.id}"):
                pdf_bytes = generate_receipt_pdf(payment, pupil, term,
                    get_setting(db, "school_name", SCHOOL_NAME),
                    get_setting(db, "school_address", SCHOOL_ADDRESS),
                    get_setting(db, "school_phones", SCHOOL_PHONES))
                st.download_button("Download receipt", pdf_bytes, f"{payment.receipt_no}.pdf",
                                   "application/pdf", key=f"download_receipt_{payment.id}")


def page_messaging(db, user):
    st.header("Private Messages")
    allowed_roles = MESSAGE_RULES.get(user.role, set())
    if user.role in {"Proprietor", "Proprietress", "Principal", "Admin"}:
        recipients = db.scalars(select(User).where(User.id != user.id, User.active.is_(True), User.verified.is_(True)).order_by(User.full_name)).all()
    else:
        recipients = db.scalars(select(User).where(User.role.in_(allowed_roles), User.active.is_(True), User.verified.is_(True)).order_by(User.full_name)).all()
    with st.expander("Compose message"):
        if not recipients:
            st.info("No eligible recipients are available.")
        else:
            with st.form("message_form"):
                recipient = st.selectbox("Recipient", recipients, format_func=lambda x: f"{x.full_name} — {x.role}")
                subject = st.text_input("Subject")
                body = st.text_area("Message", height=150)
                send = st.form_submit_button("Send message")
            if send and body.strip():
                # Enforce permission again at write time, not only in the recipient list.
                if recipient.role not in allowed_roles:
                    st.error("You are not permitted to message this recipient.")
                else:
                    db.add(SchoolMessage(sender_id=user.id, recipient_id=recipient.id,
                                         subject=subject.strip(), body=body.strip()))
                    audit(db, user.id, "message_sent", "message", "", f"to user {recipient.id}")
                    db.commit()
                    st.success("Message sent.")
                    st.rerun()
    st.subheader("Inbox")
    inbox = db.execute(select(SchoolMessage, User).join(User, User.id == SchoolMessage.sender_id)
                       .where(SchoolMessage.recipient_id == user.id)
                       .order_by(desc(SchoolMessage.sent_at))).all()
    for message, sender in inbox:
        with st.expander(f"{message.subject or 'No subject'} — from {sender.full_name} · {message.sent_at:%d %b %Y %H:%M}"):
            st.write(message.body)
            if message.read_at is None:
                message.read_at = datetime.now(timezone.utc)
                db.commit()
    st.subheader("Sent")
    sent = db.execute(select(SchoolMessage, User).join(User, User.id == SchoolMessage.recipient_id)
                       .where(SchoolMessage.sender_id == user.id)
                       .order_by(desc(SchoolMessage.sent_at)).limit(30)).all()
    for message, recipient in sent:
        with st.expander(f"To {recipient.full_name}: {message.subject or 'No subject'}"):
            st.write(message.body)


def page_announcements(db, user):
    st.header("Announcements")
    if user.role in ANNOUNCEMENT_ROLES:
        with st.expander("Publish announcement"):
            with st.form("announcement_form"):
                title = st.text_input("Title")
                body = st.text_area("Announcement", height=150)
                publish = st.form_submit_button("Publish")
            if publish and title.strip() and body.strip():
                db.add(Announcement(title=title.strip(), body=body.strip(), author_id=user.id))
                audit(db, user.id, "announcement_published", "announcement", title)
                db.commit()
                st.success("Announcement published.")
                st.rerun()
    items = db.scalars(select(Announcement).where(Announcement.active.is_(True)).order_by(desc(Announcement.published_at))).all()
    for item in items:
        with st.container(border=True):
            st.subheader(item.title)
            st.write(item.body)
            st.caption(item.published_at.strftime("%d %B %Y"))


def page_timetable(db, user):
    st.header("Timetable")
    if user.role in MANAGEMENT_ROLES:
        with st.expander("Add timetable entry"):
            classes = db.scalars(select(ClassRoom).where(ClassRoom.active.is_(True))).all()
            subjects = db.scalars(select(Subject).where(Subject.active.is_(True))).all()
            teachers = db.scalars(select(User).where(User.role == "Teacher", User.active.is_(True))).all()
            if classes and subjects:
                with st.form("timetable_form"):
                    classroom = st.selectbox("Class", classes, format_func=lambda x: x.name)
                    day = st.selectbox("Day", ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"])
                    subject = st.selectbox("Subject", subjects, format_func=lambda x: x.name)
                    teacher = st.selectbox("Teacher (optional)", [None] + teachers,
                                           format_func=lambda x: "Not assigned" if x is None else x.full_name)
                    a, b = st.columns(2)
                    start = a.text_input("Start time", "08:00")
                    end = b.text_input("End time", "08:40")
                    room = st.text_input("Room")
                    save = st.form_submit_button("Save timetable entry")
                if save:
                    if not re.match(r"^\d{2}:\d{2}$", start) or not re.match(r"^\d{2}:\d{2}$", end):
                        st.error("Use 24-hour HH:MM time format.")
                    else:
                        db.add(TimetableEntry(classroom_id=classroom.id, day_name=day,
                            start_time=start, end_time=end, subject_id=subject.id,
                            teacher_id=teacher.id if teacher else None, room=room))
                        audit(db, user.id, "timetable_entry_created", "timetable", classroom.id, f"{day} {start}-{end}")
                        db.commit()
                        st.success("Timetable entry saved.")
                        st.rerun()
    classes = db.scalars(select(ClassRoom).where(ClassRoom.active.is_(True))).all()
    if not classes:
        return
    if user.role == "Teacher":
        assignments = teacher_class_ids(db, user)
        classes = [c for c in classes if c.id in assignments]
    if user.role in {"Parent", "Student"}:
        ids = visible_pupil_ids(db, user)
        linked = db.scalars(select(Pupil.classroom_id).where(Pupil.id.in_(ids) if ids else Pupil.id == -1)).all()
        classes = [c for c in classes if c.id in set(linked)]
    if not classes:
        st.info("No timetable is available for your linked class.")
        return
    classroom = st.selectbox("View class", classes, format_func=lambda x: x.name)
    entries = db.execute(select(TimetableEntry, Subject, User)
                         .join(Subject, Subject.id == TimetableEntry.subject_id)
                         .outerjoin(User, User.id == TimetableEntry.teacher_id)
                         .where(TimetableEntry.classroom_id == classroom.id)
                         .order_by(TimetableEntry.day_name, TimetableEntry.start_time)).all()
    st.dataframe([{"Day": e.day_name, "Time": f"{e.start_time}–{e.end_time}",
                   "Subject": s.name, "Teacher": t.full_name if t else "—", "Room": e.room}
                  for e,s,t in entries], use_container_width=True, hide_index=True)


def page_library(db, user):
    st.header("School Library")
    if user.role in MANAGEMENT_ROLES:
        with st.expander("Add book"):
            with st.form("book_form"):
                title = st.text_input("Book title")
                author = st.text_input("Author")
                isbn = st.text_input("ISBN")
                copies = st.number_input("Copies", min_value=1, value=1)
                save = st.form_submit_button("Add book")
            if save and title.strip():
                db.add(LibraryBook(title=title.strip(), author=author.strip(), isbn=isbn.strip(),
                                   copies_total=int(copies), copies_available=int(copies)))
                audit(db, user.id, "library_book_added", "library_book", title)
                db.commit()
                st.success("Book added.")
                st.rerun()
    books = db.scalars(select(LibraryBook).order_by(LibraryBook.title)).all()
    st.dataframe([{"Title": b.title, "Author": b.author, "ISBN": b.isbn,
                   "Total copies": b.copies_total, "Available": b.copies_available} for b in books],
                 use_container_width=True, hide_index=True)


def page_users(db, user):
    require_roles(user, OWNER_ROLES | {"Principal"})
    st.header("User & Account Administration")

    st.subheader("Generate staff ID")
    with st.form("generate_staff_id"):
        category = st.selectbox("Appointment type", ["Permanent", "Temporary"])
        expiry = st.date_input("Temporary appointment expiry", value=date.today() + timedelta(days=90)) if category == "Temporary" else None
        generate_id = st.form_submit_button("Generate ID")
    if generate_id:
        import string
        suffix = None
        for _ in range(50):
            candidate = f"{secrets.randbelow(100):02d}{secrets.choice(string.ascii_uppercase)}{secrets.choice(string.ascii_uppercase)}"
            full_code = f"{STAFF_ID_PREFIX[category]}-{candidate}"
            if not db.scalar(select(StaffID).where(StaffID.code == full_code)):
                suffix = full_code
                break
        if suffix:
            db.add(StaffID(code=suffix, category=category, expires_at=expiry, generated_by=user.id))
            audit(db, user.id, "staff_id_generated", "staff_id", suffix, category)
            db.commit()
            st.success(f"Generated staff ID: {suffix}")
            st.code(suffix)
        else:
            st.error("Unable to generate a unique staff ID. Please retry.")

    pending_staff = db.scalars(select(User).where(User.approval_status == "pending")).all()
    if pending_staff:
        st.subheader("Pending staff approval")
        for pending_user in pending_staff:
            with st.container(border=True):
                st.write(f"{pending_user.full_name} · {pending_user.role} · {pending_user.staff_id or 'No ID'}")
                approve_col, reject_col = st.columns(2)
                if approve_col.button("Approve", key=f"approve_staff_{pending_user.id}"):
                    pending_user.approval_status = "approved"
                    pending_user.active = True
                    audit(db, user.id, "staff_approved", "user", pending_user.id)
                    db.commit()
                    st.rerun()
                if reject_col.button("Reject", key=f"reject_staff_{pending_user.id}"):
                    pending_user.approval_status = "rejected"
                    pending_user.active = False
                    audit(db, user.id, "staff_rejected", "user", pending_user.id)
                    db.commit()
                    st.rerun()
    issued_ids = db.scalars(select(StaffID).order_by(StaffID.id.desc()).limit(100)).all()
    if issued_ids:
        st.dataframe([{"Staff ID": x.code, "Type": x.category, "Expiry": x.expires_at,
                       "Claimed": bool(x.claimed_by), "Active": x.active} for x in issued_ids],
                     use_container_width=True, hide_index=True)
    st.info("Owner accounts are provisioned only through secure Streamlit Secrets. They cannot be created through this screen.")
    with st.expander("Create staff account"):
        with st.form("staff_form"):
            name = st.text_input("Full name")
            email = st.text_input("Email").strip().lower()
            phone = st.text_input("Phone")
            role = st.selectbox("Role", ["Principal", "Admin", "Accountant", "Teacher"])
            temporary_password = st.text_input("Temporary password (minimum 12 characters)", type="password")
            create = st.form_submit_button("Create staff account")
        if create:
            if len(temporary_password) < 12 or not name.strip() or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                st.error("Provide valid details and a password of at least 12 characters.")
            elif db.scalar(select(User).where(func.lower(User.email) == email)):
                st.error("Unable to create account with those details.")
            else:
                new_user = User(full_name=name.strip(), email=email, phone=phone.strip(),
                                password_hash=hash_password(temporary_password), role=role,
                                active=True, verified=False)
                db.add(new_user)
                db.flush()
                raw = create_token(db, new_user, "verify", 30)
                audit(db, user.id, "staff_account_created", "user", new_user.id, role)
                db.commit()
                try:
                    send_email(email, "Verify your Excellent SSMS staff account",
                               f"Hello {name},\n\nYour account verification code is:\n{raw}\n\nPlease verify before signing in.")
                    st.success("Staff account created. Verification email sent.")
                except Exception:
                    logger.exception("Staff verification email failed")
                    st.warning("Account created but verification email failed. Check SMTP settings.")
    users = db.scalars(select(User).order_by(User.role, User.full_name)).all()
    st.dataframe([{"Name": u.full_name, "Email": u.email, "Role": u.role,
                   "Active": u.active, "Verified": u.verified, "Created": u.created_at}
                  for u in users], use_container_width=True, hide_index=True)
    staff = [u for u in users if u.role not in OWNER_ROLES and u.id != user.id]
    if staff:
        target = st.selectbox("Select account to manage", staff, format_func=lambda x: f"{x.full_name} — {x.role}")
        if st.button("Toggle account active status"):
            target.active = not target.active
            audit(db, user.id, "account_status_changed", "user", target.id, f"active={target.active}")
            db.commit()
            st.success("Account status updated.")
            st.rerun()


def page_staff_attendance(db, user):
    require_roles(user, OWNER_ROLES | {"Principal", "Admin"})
    st.header("Staff Attendance")
    staff = db.scalars(select(User).where(User.role.in_(["Principal","Admin","Accountant","Teacher"]), User.active.is_(True))).all()
    day = st.date_input("Date", value=date.today(), key="staff_att_day")
    if not staff:
        st.info("No staff accounts.")
        return
    for person in staff:
        a, b = st.columns([3, 2])
        a.write(person.full_name)
        status = b.selectbox("Status", ["Present","Absent","Late"], key=f"staff_{person.id}_{day}")
        if st.button("Save", key=f"staffsave_{person.id}_{day}"):
            existing = db.scalar(select(StaffAttendance).where(
                StaffAttendance.staff_id == person.id, StaffAttendance.attendance_date == day))
            if existing:
                existing.status = status
                existing.marked_by = user.id
            else:
                db.add(StaffAttendance(staff_id=person.id, attendance_date=day, status=status, marked_by=user.id))
            audit(db, user.id, "staff_attendance_saved", "user", person.id, f"{day}: {status}")
            db.commit()
            st.toast("Staff attendance saved.")


def page_settings(db, user):
    require_roles(user, OWNER_ROLES | {"Principal"})
    st.header("School Settings")
    keys = ["school_name","school_motto","school_address","school_phones","established","receipt_prefix"]
    labels = ["School name","School motto","Address","Phone numbers","Established","Receipt prefix"]
    values = {}
    with st.form("settings_form"):
        for key, label in zip(keys, labels):
            values[key] = st.text_input(label, value=get_setting(db, key, ""))
        secondary = st.checkbox("Enable secondary school classes", value=get_setting(db, "secondary_enabled", "false").lower() == "true")
        save = st.form_submit_button("Save school settings")
    if save:
        for key, value in values.items():
            item = db.get(SchoolSetting, key)
            if item:
                item.value = value.strip()
            else:
                db.add(SchoolSetting(key=key, value=value.strip()))
        item = db.get(SchoolSetting, "secondary_enabled")
        if item:
            item.value = "true" if secondary else "false"
        else:
            db.add(SchoolSetting(key="secondary_enabled", value="true" if secondary else "false"))
        # Toggle secondary classrooms only; existing primary records remain unchanged.
        for classroom in db.scalars(select(ClassRoom)).all():
            if classroom.level == "Secondary":
                classroom.active = secondary
        audit(db, user.id, "school_settings_updated", "settings", "school")
        db.commit()
        st.success("Settings saved.")
        st.rerun()
    st.caption("Upload the school badge as a repository asset or configure durable object storage before using it in generated PDFs.")


def page_audit(db, user):
    require_roles(user, OWNER_ROLES | {"Principal"})
    st.header("Audit & Security Logs")
    tab1, tab2 = st.tabs(["Security events", "Administrative audit"])
    with tab1:
        events = db.execute(select(LoginEvent, User).outerjoin(User, User.id == LoginEvent.user_id)
                            .order_by(desc(LoginEvent.occurred_at)).limit(500)).all()
        st.dataframe([{"Time": e.occurred_at, "User": u.full_name if u else "Unknown",
                       "Email attempted": e.email_attempted, "Event": e.event, "Detail": e.detail}
                      for e,u in events], use_container_width=True, hide_index=True)
    with tab2:
        logs = db.execute(select(AuditLog, User).outerjoin(User, User.id == AuditLog.actor_id)
                          .order_by(desc(AuditLog.occurred_at)).limit(500)).all()
        st.dataframe([{"Time": a.occurred_at, "Actor": u.full_name if u else "System",
                       "Action": a.action, "Entity": a.entity_type, "Entity ID": a.entity_id,
                       "Detail": a.detail} for a,u in logs], use_container_width=True, hide_index=True)


def page_my_profile(db, user):
    st.header("My Profile & Security")
    st.write(f"**Name:** {user.full_name}")
    st.write(f"**Email:** {user.email}")
    st.write(f"**Role:** {user.role}")
    st.write(f"**Email verified:** {'Yes' if user.verified else 'No'}")
    with st.form("change_password_form"):
        old = st.text_input("Current password", type="password")
        new = st.text_input("New password (minimum 12 characters)", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        change = st.form_submit_button("Change password")
    if change:
        if not verify_password(old, user.password_hash):
            st.error("Current password is incorrect.")
        elif len(new) < 12 or new != confirm:
            st.error("New passwords must match and contain at least 12 characters.")
        else:
            user.password_hash = hash_password(new)
            # Revoke all outstanding tokens and terminate other authenticated sessions at next auth check.
            for token in db.scalars(select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.used_at.is_(None))).all():
                token.used_at = datetime.now(timezone.utc)
            audit(db, user.id, "password_changed", "user", user.id)
            record_login_event(db, user.id, user.email, "password_changed")
            db.commit()
            st.success("Password changed. Sign out and sign in again on your devices.")


# ---------------------------------------------------------------------------
# MAIN APPLICATION ROUTER
# ---------------------------------------------------------------------------

def main():
    with SessionLocal() as db:
        user = current_user(db)
        if not user:
            auth_screen()
            return

        if user.role == "Student" and not user.admission_verified:
            st.title("Activate your Student Portal")
            st.info("Your account is created. Enter the official admission number issued by Excellent Posterity Academy to link your school record.")
            with st.form("student_admission_verification"):
                admission_no = st.text_input("Official admission number", placeholder="EPA/26/001")
                confirm_link = st.form_submit_button("Verify admission number")
            if confirm_link:
                pupil = db.scalar(select(Pupil).where(
                    Pupil.admission_no == admission_no.strip().upper(),
                    Pupil.active.is_(True)
                ))
                already_linked = db.scalar(select(StudentLink).where(StudentLink.pupil_id == pupil.id)) if pupil else None
                if not pupil:
                    st.error("Admission number not found. Please check it or contact the school office.")
                elif already_linked:
                    st.error("This admission number is already linked to another student account. Contact the school office.")
                else:
                    db.add(StudentLink(user_id=user.id, pupil_id=pupil.id))
                    user.admission_verified = True
                    audit(db, user.id, "student_admission_verified", "pupil", pupil.id, pupil.admission_no)
                    db.commit()
                    st.success("Admission number verified. Your Student Portal is now active.")
                    st.rerun()
            st.stop()

        st.sidebar.markdown(f"## 🎓 {APP_NAME}")
        st.sidebar.caption(SCHOOL_NAME)
        st.sidebar.write(f"**{user.full_name}**")
        st.sidebar.caption(user.role)
        if st.sidebar.button("Log out", use_container_width=True):
            logout()

        menu = ["Dashboard", "My Profile", "Messages", "Announcements", "Timetable"]
        if user.role in MANAGEMENT_ROLES | {"Teacher"}:
            menu += ["Pupils", "Attendance", "Results", "Report Cards"]
        elif user.role in {"Parent", "Student"}:
            menu += ["Report Cards", "Fees"]
        if user.role in MANAGEMENT_ROLES | {"Accountant"}:
            if "Fees" not in menu:
                menu += ["Fees"]
        if user.role in MANAGEMENT_ROLES:
            menu += ["Academic Sessions", "Subjects & Assignments", "Library"]
        elif user.role in {"Teacher", "Parent", "Student"}:
            menu += ["Library"]
        if user.role in OWNER_ROLES | {"Principal"}:
            menu += ["Grade Management", "User Administration", "Staff Attendance", "School Settings", "Audit Logs"]
        page = st.sidebar.radio("Navigation", menu)

        if page == "Dashboard":
            render_overview(db, user)
        elif page == "My Profile":
            page_my_profile(db, user)
        elif page == "Messages":
            page_messaging(db, user)
        elif page == "Announcements":
            page_announcements(db, user)
        elif page == "Timetable":
            page_timetable(db, user)
        elif page == "Pupils":
            page_pupils(db, user)
        elif page == "Attendance":
            page_attendance(db, user)
        elif page == "Results":
            page_results(db, user)
        elif page == "Report Cards":
            page_report_cards(db, user)
        elif page == "Fees":
            page_fees(db, user)
        elif page == "Academic Sessions":
            page_academics(db, user)
        elif page == "Subjects & Assignments":
            page_subjects_assignments(db, user)
        elif page == "Library":
            page_library(db, user)
        elif page == "Grade Management":
            page_grades(db, user)
        elif page == "User Administration":
            page_users(db, user)
        elif page == "Staff Attendance":
            page_staff_attendance(db, user)
        elif page == "School Settings":
            page_settings(db, user)
        elif page == "Audit Logs":
            page_audit(db, user)

        st.sidebar.markdown("---")
        st.sidebar.caption("Excellent Education for tomorrow's leaders")


if __name__ == "__main__":
    main()
