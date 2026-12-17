"""Public Greenhouse, Lever, and Ashby adapters for canonical jobs."""

import os
import re
import time
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit, urlunsplit

import requests
from dotenv import load_dotenv

from job_contract import make_canonical_job
from mock_boards import MOCK_POSTINGS
from normalizer_client import NormalizerError, normalize_job as call_normalizer


# main.py imports this module before database.py, so load project settings here
# as well. This lets command-line mock runs read CAREERINTEL_MOCK_MODE from .env.
load_dotenv()

HEADERS = {"User-Agent": "CareerIntel-JobConnectors/2.0"}
TIMEOUT = float(os.getenv("CONNECTOR_TIMEOUT_SECONDS", "20"))
MOCK_MODE = os.getenv("CAREERINTEL_MOCK_MODE", "false").lower() in {
    "1", "true", "yes"
}


class DescriptionParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append("\n" if tag != "li" else "\n• ")

    def handle_endtag(self, tag):
        if tag in {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append("\n")

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.parts.append(text)


def clean_description(description):
    if not description:
        return ""

    decoded = str(description)
    for _ in range(3):
        unescaped = unescape(decoded)
        if unescaped == decoded:
            break
        decoded = unescaped

    parser = DescriptionParser()
    try:
        parser.feed(decoded)
        lines = [
            " ".join(line.split())
            for line in "".join(parser.parts).splitlines()
        ]
        return "\n".join(line for line in lines if line)
    except Exception:
        return decoded


def clean_url(url):
    if not url:
        return None
    parts = urlsplit(str(url).strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    return urlunsplit((
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/"),
        parts.query,
        ""
    ))


def _number(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def salary_fields(raw_salary):
    """Extract salary only from source-provided structured values."""
    if isinstance(raw_salary, list):
        for item in raw_salary:
            result = salary_fields(item)
            if result["salary_min"] is not None or result["salary_max"] is not None:
                return result
        return {"salary_min": None, "salary_max": None,
                "salary_currency": None, "salary_period": None}

    if not isinstance(raw_salary, dict):
        return {"salary_min": None, "salary_max": None,
                "salary_currency": None, "salary_period": None}

    # Lever salaryRange, Greenhouse pay_input_ranges, and Ashby salary tiers.
    minimum = raw_salary.get("min", raw_salary.get("min_value"))
    maximum = raw_salary.get("max", raw_salary.get("max_value"))
    if minimum is None and raw_salary.get("min_cents") is not None:
        minimum = float(raw_salary["min_cents"]) / 100
    if maximum is None and raw_salary.get("max_cents") is not None:
        maximum = float(raw_salary["max_cents"]) / 100

    if minimum is None and maximum is None:
        tiers = raw_salary.get("compensationTiers") or []
        for tier in tiers:
            components = tier.get("components") or []
            salary = next(
                (part for part in components
                 if str(part.get("compensationType", "")).lower() == "salary"),
                None
            )
            if salary:
                minimum = salary.get("minValue")
                maximum = salary.get("maxValue")
                raw_salary = salary
                break

    return {
        "salary_min": _number(minimum),
        "salary_max": _number(maximum),
        "salary_currency": (
            raw_salary.get("currency")
            or raw_salary.get("currencyCode")
            or raw_salary.get("currency_type")
        ),
        "salary_period": raw_salary.get("interval") or raw_salary.get("unit")
    }


def _remote_type(value):
    value = str(value or "").strip().lower().replace("_", "-")
    mapping = {
        "onsite": "onsite", "on-site": "onsite", "on site": "onsite",
        "hybrid": "hybrid", "remote": "remote"
    }
    return mapping.get(value, "unknown")


def _mock_mode_for(source):
    if not MOCK_MODE:
        return None
    return MOCK_POSTINGS[source]


def get_json(url):
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def normalize_job(
    source, job_id, title, company, location, department,
    employment_type, posted_at, job_url, description=None,
    salary=None, remote_type=None, team=None, board_id=None,
    mock_normalized=None, source_requirements=None
):
    """Map source fields, ask Mathan to normalize missing fields, validate."""
    description_text = clean_description(description)
    source_salary = salary_fields(salary)
    source_record = {
        "source": source,
        "external_id": str(job_id) if job_id is not None else None,
        "company": company,
        "title": title,
        "url": clean_url(job_url),
        "board_id": board_id,
        "location_raw": location,
        "remote_type": _remote_type(remote_type),
        "employment_type": employment_type,
        "department": department,
        "team": team,
        "posted_at": posted_at,
        "description_text": description_text,
        "requirements": None,
        **source_salary
    }
    source_meta = {
        "source": source,
        "external_id": source_record["external_id"],
        "company": company,
        "title": title,
        "location_raw": location,
        "team": team,
        "department": department,
        "employment_type": employment_type,
        "salary_min": source_salary["salary_min"],
        "salary_max": source_salary["salary_max"],
        "salary_currency": source_salary["salary_currency"],
        "salary_period": source_salary["salary_period"],
        "posted_at": posted_at,
        "mock_normalized": mock_normalized or {}
    }
    normalizer_text = description_text
    if source_requirements:
        source_sections = "\n\n".join(
            clean_description(section)
            for section in source_requirements
            if section
        )
        if source_sections:
            normalizer_text = f"{description_text}\n\n{source_sections}".strip()

    try:
        normalized = call_normalizer(normalizer_text, source_meta)
    except NormalizerError as error:
        # Keep the public job posting even when the normalizer is unavailable.
        # The sync report will identify this job as needing normalization.
        canonical = make_canonical_job(source_record, {})
        canonical["_normalization_error"] = str(error)
        return canonical

    return make_canonical_job(source_record, normalized)


def collect_greenhouse(board, company_name=None):
    items = _mock_mode_for("greenhouse")
    if items is None:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        data = get_json(url)
        items = data.get("jobs", [])

    jobs = []
    for item in items:
        location = item.get("location") or {}
        departments = item.get("departments") or []
        department = ", ".join(
            entry.get("name", "") for entry in departments
            if entry.get("name")
        ) or None
        raw_salary = item.get("pay_input_ranges")

        if raw_salary is None and not MOCK_MODE and os.getenv(
            "FETCH_GREENHOUSE_PAY_RANGES", "false"
        ).lower() in {"1", "true", "yes"}:
            try:
                detail_url = (
                    f"https://boards-api.greenhouse.io/v1/boards/{board}/"
                    f"jobs/{item['id']}?pay_transparency=true"
                )
                raw_salary = get_json(detail_url).get("pay_input_ranges")
                time.sleep(0.1)
            except (requests.RequestException, KeyError, ValueError):
                raw_salary = None

        job = normalize_job(
            source="greenhouse",
            job_id=item.get("id"),
            title=item.get("title"),
            company=item.get("company_name") or company_name or board,
            location=location.get("name"),
            department=department,
            employment_type=item.get("employment_type"),
            posted_at=item.get("first_published") or item.get("updated_at"),
            job_url=item.get("absolute_url"),
            description=item.get("content"),
            salary=raw_salary,
            remote_type=item.get("remote_type"),
            team=item.get("team"),
            board_id=board,
            mock_normalized=item.get("mock_normalized")
        )
        if job:
            jobs.append(job)
    return jobs


def collect_lever(board, company_name=None):
    items = _mock_mode_for("lever")
    if items is None:
        items = get_lever_postings(board)

    jobs = []
    for item in items:
        categories = item.get("categories") or {}
        created_at = item.get("createdAt")
        posted_at = (
            datetime.fromtimestamp(created_at / 1000, tz=timezone.utc).isoformat()
            if created_at else None
        )
        description = item.get("descriptionPlain") or item.get("description")
        requirement_sections = []
        for section in item.get("lists") or []:
            label = section.get("text") or ""
            if re.search(r"require|qualif|experience|skills", label, re.I):
                content = clean_description(section.get("content"))
                if content:
                    requirement_sections.append(f"{label.strip()}\n{content}")

        job = normalize_job(
            source="lever",
            job_id=item.get("id"),
            title=item.get("text"),
            company=item.get("company") or company_name or board,
            location=categories.get("location"),
            department=categories.get("department"),
            employment_type=categories.get("commitment"),
            posted_at=posted_at,
            job_url=item.get("hostedUrl"),
            description=description,
            salary=item.get("salaryRange"),
            remote_type=item.get("workplaceType"),
            team=categories.get("team"),
            board_id=board,
            mock_normalized=item.get("mock_normalized"),
            source_requirements=requirement_sections or None
        )
        if job:
            jobs.append(job)
    return jobs


def get_lever_postings(board, page_size=100):
    """Fetch every published Lever posting using skip/limit pages."""
    postings = []
    skip = 0
    while True:
        query = urlencode({"mode": "json", "skip": skip, "limit": page_size})
        url = f"https://api.lever.co/v0/postings/{board}?{query}"
        page = get_json(url)
        if not isinstance(page, list):
            raise ValueError(f"Lever returned an unexpected response for {board}.")
        postings.extend(page)
        if len(page) < page_size:
            break
        skip += len(page)
    return postings


def collect_ashby(board, company_name=None):
    items = _mock_mode_for("ashby")
    if items is None:
        url = (
            f"https://api.ashbyhq.com/posting-api/job-board/{board}"
            "?includeCompensation=true"
        )
        data = get_json(url)
        items = data.get("jobs", [])

    jobs = []
    for item in items:
        if item.get("isListed") is False:
            continue
        compensation = item.get("compensation") or {}
        workplace = item.get("workplaceType")
        if not workplace and item.get("isRemote") is True:
            workplace = "remote"

        job = normalize_job(
            source="ashby",
            job_id=item.get("id"),
            title=item.get("title"),
            company=item.get("organizationName") or company_name or board,
            location=item.get("location"),
            department=item.get("department"),
            employment_type=item.get("employmentType"),
            posted_at=item.get("publishedAt"),
            job_url=item.get("jobUrl"),
            description=item.get("descriptionPlain") or item.get("descriptionHtml"),
            salary=compensation,
            remote_type=workplace,
            team=item.get("team"),
            board_id=board,
            mock_normalized=item.get("mock_normalized")
        )
        if job:
            jobs.append(job)
    return jobs
