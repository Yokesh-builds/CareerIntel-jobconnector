"""PostgreSQL persistence for the shared public-job contract."""

import os
import re
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher

from dotenv import load_dotenv
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    and_,
    case,
    cast,
    func,
    or_
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base, sessionmaker


load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://localhost/careerintel"
)
Base = declarative_base()
_engine = None


def get_engine():
    global _engine
    if not DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg://")):
        scheme = DATABASE_URL.split(":", 1)[0] if ":" in DATABASE_URL else "missing"
        raise RuntimeError(
            "CareerIntel Round 2 requires a running PostgreSQL database, but "
            f"DATABASE_URL currently uses '{scheme}'. Install/start PostgreSQL, "
            "create the 'careerintel' database, then set DATABASE_URL in .env "
            "to 'postgresql+psycopg://postgres:<your-password>@localhost:5432/careerintel'."
        )
    if _engine is None:
        from sqlalchemy import create_engine
        _engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_recycle=1800
        )
    return _engine


def Session():
    return sessionmaker(
        bind=get_engine(),
        expire_on_commit=False
    )()


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True)
    source = Column(String(30), nullable=False)
    external_id = Column(String(200), nullable=False)
    company = Column(String(300), nullable=False)
    title = Column(String(500), nullable=False)
    url = Column(Text)
    dedupe_key = Column(Text, nullable=False)

    board_id = Column(String(300), nullable=False)
    location_raw = Column(Text)
    city = Column(String(200))
    state_region = Column(String(200))
    country = Column(String(200))
    remote_type = Column(String(20), nullable=False, default="unknown")

    salary_min = Column(Numeric)
    salary_max = Column(Numeric)
    salary_currency = Column(String(12))
    salary_period = Column(String(50))

    seniority = Column(String(100))
    employment_type = Column(String(100))
    description_text = Column(Text, nullable=False, default="")
    posted_at = Column(DateTime(timezone=True))
    last_seen_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
    state = Column(String(20), nullable=False, default="active")

    requirements = Column(JSONB, nullable=False, default=list)
    team = Column(String(300))
    department = Column(String(300))
    likely_duplicate = Column(Boolean, nullable=False, default=False)

    __table_args__ = (
        UniqueConstraint(
            "source", "board_id", "external_id",
            name="uq_job_source_board_external_id"
        ),
        CheckConstraint(
            "remote_type IN ('onsite', 'hybrid', 'remote', 'unknown')",
            name="ck_job_remote_type"
        ),
        CheckConstraint(
            "state IN ('active', 'stale')",
            name="ck_job_state"
        ),
        Index("idx_job_title", "title"),
        Index("idx_job_company", "company"),
        Index("idx_job_location", "city", "state_region", "country"),
        Index("idx_job_source_state", "source", "state"),
        Index("idx_job_dedupe_key", "dedupe_key")
    )

    # Transitional aliases used by the existing Flask templates.
    @property
    def location(self):
        return self.location_raw

    @property
    def job_url(self):
        return self.url

    @property
    def description(self):
        return self.description_text

    @property
    def status(self):
        return self.state

    @property
    def salary(self):
        if self.salary_min is None and self.salary_max is None:
            return None
        currency = f"{self.salary_currency} " if self.salary_currency else ""
        if self.salary_min is not None and self.salary_max is not None:
            value = f"{currency}{self.salary_min:,.0f}–{self.salary_max:,.0f}"
        elif self.salary_min is not None:
            value = f"From {currency}{self.salary_min:,.0f}"
        else:
            value = f"Up to {currency}{self.salary_max:,.0f}"
        return f"{value} ({self.salary_period})" if self.salary_period else value


def initialize_database():
    """Create the Round 2 PostgreSQL schema; public jobs are shared rows."""
    Base.metadata.create_all(get_engine())


def _normalized_text(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def _same_location(candidate, item):
    left_raw = _normalized_text(candidate.location_raw)
    right_raw = _normalized_text(item.get("location_raw"))
    if left_raw and right_raw:
        return left_raw == right_raw

    left_city = _normalized_text(candidate.city)
    right_city = _normalized_text(item.get("city"))
    if not left_city or left_city != right_city:
        return False

    for field in ("state_region", "country"):
        left = _normalized_text(getattr(candidate, field, None))
        right = _normalized_text(item.get(field))
        if left and right:
            if left != right:
                return False
    return True


def _same_opening(candidate, item):
    for field in ("team", "department"):
        left = (getattr(candidate, field) or "").strip().casefold()
        right = (item.get(field) or "").strip().casefold()
        if left and right and left != right:
            return False

    if not _same_location(candidate, item):
        return False

    left_title = re.sub(r"[^a-z0-9]+", " ", candidate.title.lower()).strip()
    right_title = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()
    return SequenceMatcher(None, left_title, right_title).ratio() >= 0.90


def save_jobs(jobs):
    session = Session()
    inserted = 0
    updated = 0

    try:
        now = datetime.now(timezone.utc)
        for item in jobs:
            identity = {
                "source": item["source"],
                "board_id": item["board_id"],
                "external_id": item["external_id"]
            }
            existing = session.query(Job).filter_by(**identity).first()

            if existing:
                for key, value in item.items():
                    if key in {"id", "last_seen_at", "likely_duplicate"}:
                        continue
                    setattr(existing, key, value)
                existing.last_seen_at = now
                existing.state = "active"
                updated += 1
                continue

            candidate_query = session.query(Job).filter(
                Job.state == "active",
                func.lower(Job.company) == item["company"].lower()
            )
            candidates = candidate_query.all()
            values = dict(item)
            values["last_seen_at"] = now
            values["state"] = "active"
            matches = [candidate for candidate in candidates if _same_opening(candidate, item)]
            values["likely_duplicate"] = bool(matches)
            for candidate in matches:
                candidate.likely_duplicate = True
            session.add(Job(**values))
            inserted += 1

        session.commit()
        return inserted, updated
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def mark_missing_jobs_stale(successful_boards, collection_started_at):
    """Mark absent postings stale only after their board fetch succeeded."""
    if not successful_boards:
        return 0

    normalized = {
        (source.lower(), board_id.casefold())
        for source, board_id, _company in successful_boards
    }
    sources = {source for source, _board in normalized}
    started = collection_started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)

    session = Session()
    changed = 0
    try:
        rows = session.query(Job).filter(
            Job.state == "active",
            Job.source.in_(sources)
        ).all()
        for row in rows:
            identity = (row.source.lower(), row.board_id.casefold())
            if identity in normalized and row.last_seen_at < started:
                row.state = "stale"
                changed += 1
        session.commit()
        return changed
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def search_jobs(keyword="", source="", company="", location="", page=1, per_page=20):
    session = Session()
    try:
        query = session.query(Job).filter(Job.state == "active")
        fields = [
            Job.title, Job.company, Job.location_raw, Job.department,
            Job.team, Job.description_text, cast(Job.requirements, Text)
        ]
        words = list(dict.fromkeys(re.findall(r"[a-z0-9]+", keyword.lower())))
        for word in words:
            query = query.filter(or_(*[field.ilike(f"%{word}%") for field in fields]))
        if source:
            query = query.filter(Job.source == source.lower())
        if company:
            query = query.filter(Job.company.ilike(f"%{company}%"))
        if location:
            query = query.filter(Job.location_raw.ilike(f"%{location}%"))

        total = query.count()
        if words:
            phrase = " ".join(words)
            all_title = and_(*[Job.title.ilike(f"%{word}%") for word in words])
            any_title = or_(*[Job.title.ilike(f"%{word}%") for word in words])
            rank = case(
                (Job.title.ilike(f"%{phrase}%"), 0),
                (all_title, 1),
                (any_title, 2),
                else_=3
            )
            query = query.order_by(rank, Job.posted_at.desc().nullslast(), Job.id.desc())
        else:
            query = query.order_by(Job.posted_at.desc().nullslast(), Job.id.desc())

        jobs = query.offset((max(1, page) - 1) * per_page).limit(per_page).all()
        return jobs, total
    finally:
        session.close()


def get_job_by_id(job_id):
    session = Session()
    try:
        return session.query(Job).filter(
            Job.id == job_id,
            Job.state == "active"
        ).first()
    finally:
        session.close()


def get_dashboard_statistics():
    session = Session()
    try:
        return {
            "total_jobs": session.query(func.count(Job.id)).filter(
                Job.state == "active"
            ).scalar() or 0,
            "total_companies": session.query(
                func.count(func.distinct(Job.company))
            ).filter(Job.state == "active").scalar() or 0,
            "total_sources": session.query(
                func.count(func.distinct(Job.source))
            ).filter(Job.state == "active").scalar() or 0
        }
    finally:
        session.close()


def get_filter_options():
    session = Session()
    try:
        companies = [row[0] for row in session.query(Job.company).filter(
            Job.state == "active"
        ).distinct().order_by(Job.company).all()]
        locations = [row[0] for row in session.query(Job.location_raw).filter(
            Job.state == "active",
            Job.location_raw.isnot(None)
        ).distinct().order_by(Job.location_raw).all()]
        return companies, locations
    finally:
        session.close()
