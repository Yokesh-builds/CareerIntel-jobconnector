"""Job connector runner. Each board is isolated so one failure won't stop sync."""

import time
import os
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from board_registry import get_all_company_boards
from collectors import (
    collect_ashby,
    collect_greenhouse,
    collect_lever
)
from database import (
    initialize_database,
    mark_missing_jobs_stale,
    save_jobs,
    search_jobs
)


COLLECTORS = {
    "greenhouse": collect_greenhouse,
    "lever": collect_lever,
    "ashby": collect_ashby
}


def select_boards(boards, limit=None):
    """Select a source-balanced prefix so small runs exercise all ATS adapters."""
    if limit is None or limit >= len(boards):
        return list(boards)

    if limit < 1:
        raise ValueError("board_limit must be a positive integer")

    by_source = {}

    for entry in boards:
        source = entry["source"].lower()
        by_source.setdefault(source, []).append(entry)

    selected = []
    offset = 0
    sources = list(by_source)

    while len(selected) < limit:
        added_this_round = False

        for source in sources:
            source_boards = by_source[source]

            if offset < len(source_boards):
                selected.append(source_boards[offset])
                added_this_round = True

                if len(selected) == limit:
                    break

        if not added_this_round:
            break

        offset += 1

    return selected


def remove_duplicates(jobs):
    """Remove repeated records from one fetched batch."""
    unique = []
    seen = set()

    for job in jobs:
        key = (
            job["source"].lower(),
            (job.get("board_id") or "").casefold(),
            job["external_id"]
        )

        if key in seen:
            continue

        seen.add(key)
        unique.append(job)

    return unique, len(jobs) - len(unique)


def collect_and_store_all_jobs(board_limit=None):
    """Fetch each configured board and save its jobs to PostgreSQL."""
    initialize_database()
    started_at = datetime.now(timezone.utc)

    summary = {
        "boards": 0,
        "jobs_seen": 0,
        "duplicates_skipped": 0,
        "inserted": 0,
        "updated": 0,
        "stale": 0,
        "normalization_failures": 0,
        "normalization_warnings": [],
        "board_results": [],
        "errors": []
    }

    try:
        boards = get_all_company_boards()
    except Exception as error:
        summary["errors"].append({
            "board": None,
            "reason": str(error)
        })
        return summary

    boards = select_boards(boards, board_limit)
    summary["boards"] = len(boards)

    successful_boards = []
    delay = max(
        0.0,
        float(os.getenv("CONNECTOR_REQUEST_DELAY_SECONDS", "0.25"))
    )

    for index, entry in enumerate(boards, start=1):
        source = entry["source"].lower()
        company = entry["company"]
        board_id = entry["board"]
        board_started = time.monotonic()
        print(
            f"Starting board {index}/{len(boards)}: {company} ({source})",
            flush=True
        )

        try:
            # Fetch all currently published jobs from this company board.
            jobs = COLLECTORS[source](
                board_id,
                company_name=company
            )

            # The collector adds this temporary field when Mathan's
            # normalizer is unavailable. Record it, then remove it before
            # saving the job to PostgreSQL.
            normalization_errors = [
                job.pop("_normalization_error")
                for job in jobs
                if job.get("_normalization_error")
            ]

            unique_jobs, duplicate_count = remove_duplicates(jobs)
            inserted, updated = save_jobs(unique_jobs)

            summary["jobs_seen"] += len(jobs)
            summary["duplicates_skipped"] += duplicate_count
            summary["inserted"] += inserted
            summary["updated"] += updated
            summary["normalization_failures"] += len(
                normalization_errors
            )

            if normalization_errors:
                summary["normalization_warnings"].append({
                    "source": source,
                    "company": company,
                    "board_id": board_id,
                    "count": len(normalization_errors),
                    "reason": normalization_errors[0]
                })

            # A board counts as successful if its public feed was fetched,
            # even if normalization was unavailable.
            successful_boards.append(
                (source, board_id, company)
            )

            summary["board_results"].append({
                "source": source,
                "company": company,
                "board_id": board_id,
                "status": "success",
                "jobs_seen": len(jobs),
                "duplicates_skipped": duplicate_count,
                "inserted": inserted,
                "updated": updated,
                "normalization_failures": len(normalization_errors),
                "normalization_warning": (
                    normalization_errors[0]
                    if normalization_errors
                    else None
                ),
                "duration_seconds": round(
                    time.monotonic() - board_started,
                    3
                )
            })
            print(
                f"Finished {company}: {len(jobs)} jobs fetched; "
                f"{inserted} inserted, {updated} updated",
                flush=True
            )

        except Exception as error:
            failure = {
                "source": source,
                "company": company,
                "board_id": board_id,
                "reason": str(error)
            }

            summary["errors"].append(failure)
            summary["board_results"].append({
                **failure,
                "status": "failed"
            })
            print(f"Board failed: {company}: {error}", flush=True)

        if index % 10 == 0 or index == len(boards):
            print(f"Processed {index}/{len(boards)} boards")

        if delay > 0:
            time.sleep(delay)

    # Only jobs missing from successfully fetched boards are marked stale.
    summary["stale"] = mark_missing_jobs_stale(
        successful_boards,
        started_at
    )

    return summary


def run_collection(board_limit=None):
    """Run a sync and save a JSON report."""
    summary = collect_and_store_all_jobs(
        board_limit=board_limit
    )

    report_dir = Path(__file__).resolve().parent / "outputs"
    report_dir.mkdir(parents=True, exist_ok=True)

    report_path = report_dir / "latest_sync_report.json"
    report_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\nJob Sync Summary")
    print("----------------")
    print("Boards attempted:", summary["boards"])
    print("Jobs returned:", summary["jobs_seen"])
    print(
        "Duplicate feed records skipped:",
        summary["duplicates_skipped"]
    )
    print("Inserted:", summary["inserted"])
    print("Updated:", summary["updated"])
    print("Marked stale:", summary["stale"])
    print("Board failures:", len(summary["errors"]))
    print(
        "Jobs without normalized requirements:",
        summary["normalization_failures"]
    )
    print("Saved report:", report_path)

    print("\nPer-board results:")

    for result in summary["board_results"]:
        if result["status"] == "success":
            warning_text = ""

            if result.get("normalization_failures"):
                warning_text = (
                    f", {result['normalization_failures']} "
                    "normalization warnings"
                )

            print(
                f"- OK {result['source']} / {result['company']} "
                f"({result['board_id']}): "
                f"{result['jobs_seen']} seen, "
                f"{result['inserted']} inserted, "
                f"{result['updated']} updated"
                f"{warning_text}"
            )
        else:
            print(
                f"- FAILED {result['source']} / {result['company']} "
                f"({result['board_id']}): {result['reason']}"
            )

    return summary


def run_search():
    keyword = input(
        "Search title, skills, company or location: "
    ).strip()

    jobs, total = search_jobs(
        keyword=keyword,
        page=1,
        per_page=50
    )

    print(f"\nFound {total} active jobs.\n")

    for job in jobs:
        print(
            job.title,
            "—",
            job.company,
            "—",
            job.location_raw or "Location unknown"
        )
        print(job.url or "")
        print("-" * 60)


def main(board_limit=None):
    initialize_database()

    while True:
        print("\nCareerIntel Job Connectors")
        print("1. Sync configured job boards")
        print("2. Search active jobs")
        print("3. Exit")

        choice = input("Choose: ").strip()

        if choice == "1":
            run_collection(board_limit=board_limit)
        elif choice == "2":
            run_search()
        elif choice == "3":
            break
        else:
            print("Choose 1, 2, or 3.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CareerIntel job connectors"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=(
            "Collect only the first N configured boards "
            "(for staged runs, e.g. 5 then 20)."
        )
    )

    args = parser.parse_args()
    main(board_limit=args.limit)
