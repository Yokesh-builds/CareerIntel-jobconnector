"""Simple repeat-sync process; use a process manager to supervise it."""

import os
import time
from datetime import datetime, timezone

from main import collect_and_store_all_jobs


def run_forever():
    interval = max(60, int(os.getenv("SYNC_INTERVAL_SECONDS", "21600")))
    while True:
        started = datetime.now(timezone.utc).isoformat()
        print(f"Starting scheduled connector sync at {started}", flush=True)
        try:
            summary = collect_and_store_all_jobs()
            print(f"Connector sync result: {summary}", flush=True)
        except Exception as error:
            print(f"Connector sync failed: {error}", flush=True)
        time.sleep(interval)


if __name__ == "__main__":
    run_forever()
