"""Shared canonical job schema for the CareerIntel connector pipeline."""

from datetime import datetime, timezone
import re
import unicodedata


SOURCES = {"greenhouse", "lever", "ashby"}
REMOTE_TYPES = {"onsite", "hybrid", "remote", "unknown"}
JOB_STATES = {"active", "stale"}
REQUIREMENT_IMPORTANCE = {"essential", "preferred"}


def _text(value):
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _number(value):
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number


def _date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _key_part(value):
    value = unicodedata.normalize("NFKD", _text(value) or "")
    value = value.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def build_dedupe_key(company, title, location_raw, team=None):
    """Create a stable identity hint; location and team keep openings distinct."""
    return "|".join(
        _key_part(value)
        for value in (company, title, location_raw, team)
    )


def normalize_requirement_list(items):
    if not isinstance(items, list):
        return []

    normalized = []
    for item in items:
        if not isinstance(item, dict):
            continue
        text = _text(item.get("text"))
        importance = _text(item.get("importance"))
        if not text or importance not in REQUIREMENT_IMPORTANCE:
            continue
        normalized.append({
            "text": text,
            "importance": importance,
            "theme": _text(item.get("theme"))
        })
    return normalized


def make_canonical_job(source_record, normalized_fields=None):
    """Validate and merge one source posting with Mathan's normalization result.

    Source-provided values win. The normalizer only fills absent structured
    fields, so a model cannot overwrite explicit salary or workplace data.
    """
    source_record = dict(source_record or {})
    normalized_fields = dict(normalized_fields or {})

    source = (_text(source_record.get("source")) or "").lower()
    external_id = _text(source_record.get("external_id"))
    company = _text(source_record.get("company"))
    title = _text(source_record.get("title"))
    if source not in SOURCES:
        raise ValueError(f"Unsupported job source: {source!r}")
    if not external_id or not company or not title:
        raise ValueError("source, external_id, company, and title are required")

    remote_type = (
        _text(source_record.get("remote_type"))
        or "unknown"
    ).lower()
    if remote_type == "unknown":
        remote_type = (
            _text(normalized_fields.get("remote_type")) or "unknown"
        ).lower()
    if remote_type not in REMOTE_TYPES:
        remote_type = "unknown"

    location_raw = (
        _text(source_record.get("location_raw"))
        or _text(normalized_fields.get("location_raw"))
    )
    team = _text(source_record.get("team")) or _text(normalized_fields.get("team"))
    requirements = normalize_requirement_list(
        normalized_fields.get("requirements")
        or source_record.get("requirements")
    )

    salary_min = source_record.get("salary_min")
    if salary_min is None:
        salary_min = normalized_fields.get("salary_min")
    salary_max = source_record.get("salary_max")
    if salary_max is None:
        salary_max = normalized_fields.get("salary_max")

    return {
        "source": source,
        "external_id": external_id,
        "company": company,
        "title": title,
        "url": _text(source_record.get("url")),
        "dedupe_key": build_dedupe_key(company, title, location_raw, team),
        "location_raw": location_raw,
        "city": _text(source_record.get("city")) or _text(normalized_fields.get("city")),
        # The shared draft used "state" for both region and lifecycle. Keep
        # lifecycle `state` unambiguous; geo subdivision is `state_region`.
        "state_region": (
            _text(source_record.get("state_region"))
            or _text(normalized_fields.get("state_region"))
            or _text(normalized_fields.get("state"))
        ),
        "country": _text(source_record.get("country")) or _text(normalized_fields.get("country")),
        "remote_type": remote_type,
        "salary_min": _number(salary_min),
        "salary_max": _number(salary_max),
        "salary_currency": (
            _text(source_record.get("salary_currency"))
            or _text(normalized_fields.get("salary_currency"))
        ),
        "salary_period": (
            _text(source_record.get("salary_period"))
            or _text(normalized_fields.get("salary_period"))
        ),
        "seniority": (
            _text(source_record.get("seniority"))
            or _text(normalized_fields.get("seniority"))
        ),
        "employment_type": (
            _text(source_record.get("employment_type"))
            or _text(normalized_fields.get("employment_type"))
        ),
        "description_text": (
            _text(source_record.get("description_text"))
            or _text(normalized_fields.get("description_text"))
            or ""
        ),
        "posted_at": _date(source_record.get("posted_at")),
        "requirements": requirements,
        "team": team,
        "department": _text(source_record.get("department"))
        or _text(normalized_fields.get("department")),
        "board_id": _text(source_record.get("board_id")),
        "state": "active",
        "last_seen_at": None
    }
