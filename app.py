from flask import (
    Flask,
    render_template,
    request,
    abort
)

from math import ceil
import hmac
import os

from database import (
    initialize_database,
    search_jobs,
    get_job_by_id,
    get_dashboard_statistics,
    get_filter_options
)
from board_registry import get_all_company_boards

from main import collect_and_store_all_jobs


app = Flask(__name__)
app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "local-development-only-change-me"
)

initialize_database()


@app.route("/", methods=["GET"])
def index():
    keyword = request.args.get("q", "").strip()
    source = request.args.get("source", "").strip()
    company = request.args.get("company", "").strip()
    location = request.args.get("location", "").strip()

    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    # Show up to 20 jobs per page. More jobs are available on later pages.
    per_page = 20

    jobs, total = search_jobs(
        keyword=keyword,
        source=source,
        company=company,
        location=location,
        page=page,
        per_page=per_page
    )

    statistics = get_dashboard_statistics()
    # Configured company boards and companies with active saved jobs are
    # different counts. Keep both visible so empty/failed boards are clear.
    statistics["configured_companies"] = len(get_all_company_boards())
    companies, locations = get_filter_options()
    total_pages = max(1, ceil(total / per_page))

    return render_template(
        "index.html",
        jobs=jobs,
        keyword=keyword,
        selected_source=source,
        selected_company=company,
        selected_location=location,
        statistics=statistics,
        companies=companies,
        locations=locations,
        total=total,
        page=page,
        total_pages=total_pages
    )


@app.route("/job/<int:job_id>")
def job_details(job_id):
    job = get_job_by_id(job_id)

    if not job:
        abort(404)

    return render_template(
        "job_details.html",
        job=job
    )


@app.route("/collect", methods=["POST"])
def collect():
    # Collection is available through the protected /admin/sync route.
    abort(404)


def admin_authorized():
    expected = os.getenv("CAREERINTEL_ADMIN_TOKEN", "")
    provided = request.headers.get("Authorization", "")

    if not expected:
        return False, (
            "CAREERINTEL_ADMIN_TOKEN is not configured.",
            503
        )

    is_authorized = hmac.compare_digest(
        provided,
        f"Bearer {expected}"
    )

    if not is_authorized:
        return False, ("Unauthorized", 401)

    return True, None


def serialize_job(job):
    return {
        "source": job.source,
        "external_id": job.external_id,
        "company": job.company,
        "title": job.title,
        "url": job.url,
        "dedupe_key": job.dedupe_key,
        "location_raw": job.location_raw,
        "city": job.city,
        "state_region": job.state_region,
        "country": job.country,
        "remote_type": job.remote_type,
        "salary_min": (
            float(job.salary_min)
            if job.salary_min is not None
            else None
        ),
        "salary_max": (
            float(job.salary_max)
            if job.salary_max is not None
            else None
        ),
        "salary_currency": job.salary_currency,
        "salary_period": job.salary_period,
        "seniority": job.seniority,
        "employment_type": job.employment_type,
        "description_text": job.description_text,
        "posted_at": (
            job.posted_at.isoformat()
            if job.posted_at
            else None
        ),
        "last_seen_at": (
            job.last_seen_at.isoformat()
            if job.last_seen_at
            else None
        ),
        "state": job.state,
        "requirements": job.requirements,
        "team": job.team,
        "department": job.department,
        "likely_duplicate": job.likely_duplicate
    }


@app.route("/health", methods=["GET"])
def health():
    return {"status": "ok"}


@app.route("/api/v1/jobs", methods=["GET"])
def api_jobs():
    try:
        page = max(1, int(request.args.get("page", 1)))
        limit = min(100, max(1, int(request.args.get("limit", 20))))
    except ValueError:
        return {"error": "page and limit must be integers"}, 400

    jobs, total = search_jobs(
        keyword=request.args.get("q", "").strip(),
        source=request.args.get("source", "").strip(),
        company=request.args.get("company", "").strip(),
        location=request.args.get("location", "").strip(),
        page=page,
        per_page=limit
    )

    return {
        "items": [serialize_job(job) for job in jobs],
        "page": page,
        "limit": limit,
        "total": total
    }


@app.route("/admin/sync", methods=["POST"])
def admin_sync():
    authorized, failure = admin_authorized()

    if not authorized:
        return {"error": failure[0]}, failure[1]

    summary = collect_and_store_all_jobs()

    # 207 means some boards failed or some jobs could not be normalized.
    status_code = 207 if (
        summary["errors"]
        or summary.get("normalization_failures", 0)
    ) else 200

    return summary, status_code


@app.errorhandler(404)
def page_not_found(error):
    return render_template(
        "job_details.html",
        job=None
    ), 404


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.getenv("FLASK_DEBUG", "false").lower()
        in {"1", "true", "yes"}
    )
