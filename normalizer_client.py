"""Client for Mathan's normalize_job(raw_text, source_meta) contract."""

import os

import requests


class NormalizerError(RuntimeError):
    pass


# Stop repeating slow calls after a failed normalizer request in this run.
_normalizer_unavailable_reason = None


def _mock_normalize(raw_text, source_meta):
    """Return deterministic fake data; never used for live job postings."""
    return dict(source_meta.get("mock_normalized", {}))


def _adapt_mathans_result(payload):
    """Translate Mathan's NormalizedJob shape to CareerIntel's job fields."""
    result = payload.get("normalized_job", payload)
    if not isinstance(result, dict):
        raise NormalizerError("Normalizer response must be a JSON object.")

    adapted = dict(result)
    if "location_raw" not in adapted and result.get("location"):
        adapted["location_raw"] = result["location"]
    if "company" not in adapted and result.get("organization"):
        adapted["company"] = result["organization"]

    requirements = result.get("requirements", [])
    if not isinstance(requirements, list):
        raise NormalizerError("Normalizer requirements must be a list.")

    adapted_requirements = []
    for requirement in requirements:
        if not isinstance(requirement, dict):
            continue
        adapted_requirements.append({
            "text": requirement.get("text"),
            "importance": requirement.get("importance") or requirement.get("priority"),
            "theme": requirement.get("theme") or requirement.get("category")
        })
    adapted["requirements"] = adapted_requirements
    return adapted


def normalize_job(raw_text, source_meta):
    """Call the normalizer, or use a supplied fake response in mock mode.

    Adapts Mathan's POST /v1/jobs/normalize response to the connector contract.
    """
    global _normalizer_unavailable_reason
    source_meta = dict(source_meta or {})
    mock_mode = os.getenv("CAREERINTEL_MOCK_MODE", "false").lower() in {
        "1", "true", "yes"
    }

    if mock_mode:
        return _mock_normalize(raw_text, source_meta)

    endpoint = os.getenv("MATHAN_NORMALIZER_URL", "").strip()
    if not endpoint:
        raise NormalizerError(
            "MATHAN_NORMALIZER_URL is required when mock mode is disabled. "
            "For Mathan's current API, use /v1/jobs/normalize."
        )

    if _normalizer_unavailable_reason:
        raise NormalizerError(_normalizer_unavailable_reason)

    job_id = ":".join(
        str(source_meta[key]).strip()
        for key in ("source", "board_id", "external_id")
        if source_meta.get(key) not in (None, "")
    ) or "careerintel-job"

    try:
        # Mathan's API accepts source_meta and uses it to recover title,
        # organization, location, and salary from structured source fields.
        # Translate this project's schema names to his API's schema names.
        salary = source_meta.get("salary")
        if salary is None and (
            source_meta.get("salary_min") is not None
            or source_meta.get("salary_max") is not None
        ):
            salary = " - ".join(
                str(source_meta[key])
                for key in ("salary_min", "salary_max")
                if source_meta.get(key) is not None
            )
            if source_meta.get("salary_currency"):
                salary = f"{source_meta['salary_currency']} {salary}"
            if source_meta.get("salary_period"):
                salary = f"{salary} per {source_meta['salary_period']}"

        metadata = {
            "title": source_meta.get("title"),
            "company": source_meta.get("company"),
            "location": source_meta.get("location_raw"),
            "salary": salary
        }
        response = requests.post(
            endpoint,
            json={
                "text": raw_text or "",
                "job_id": job_id,
                "source_meta": metadata
            },
            headers={"Accept": "application/json"},
            timeout=float(os.getenv("NORMALIZER_TIMEOUT_SECONDS", "8"))
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        _normalizer_unavailable_reason = (
            f"Job normalizer request failed; remaining jobs skipped: {error}"
        )
        raise NormalizerError(_normalizer_unavailable_reason) from error

    if not isinstance(payload, dict):
        raise NormalizerError("Job normalizer must return a JSON object.")

    return _adapt_mathans_result(payload)
