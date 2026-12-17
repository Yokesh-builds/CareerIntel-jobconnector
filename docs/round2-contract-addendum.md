# Round 2 connector contract notes

## Pipeline

Each source adapter obtains currently published postings, passes cleaned description text and source metadata to `normalize_job(raw_text, source_meta)`, validates the merged result through `job_contract.make_canonical_job`, and stores it in the shared PostgreSQL `jobs` table. Explicit source values take precedence over normalizer guesses. Missing evidence remains empty or `unknown`.

Mathan's shared project documents a FastAPI endpoint at `POST /v1/jobs/normalize`. It accepts `text` and optional `job_id`; its response contains `job_id`, `title`, `organization`, `location`, `salary`, `requirements`, `normalized_text`, and `normalization_version`. The connector now adapts that response. Mathan's requirement fields use `priority` and `category`; the adapter maps them to CareerIntel's `importance` and `theme` fields. The assignment's conceptual function signature is still `normalize_job(raw_text, source_meta)`, so confirm the transport and canonical contract together before calling this integration final.

Proposed request as implemented by Mathan:

```json
{
  "text": "Cleaned job description",
  "job_id": "123"
}
```

The response is currently direct JSON, not the `source_meta` contract shape. The adapter accepts direct or `normalized_job`-wrapped responses. It maps `organization` to `company`, `location` to `location_raw`, and each requirement's `priority` / `category` to `importance` / `theme`. The connector's source fields still take precedence. Mathan's current normalized-job model does not expose a structured `seniority` or `remote_type`, so those remain unknown unless the job feed provides them. Confirm authentication, timeout, and any agreed output changes with Mathan before the live run.

## Schema ambiguity

The assignment draft uses `state` for both geographic state/province and listing lifecycle. The implementation uses `state_region` for the geographic subdivision, and reserves `state` for `active` or `stale`. This keeps both meanings in PostgreSQL without overwriting one with the other. Confirm this small schema adjustment with Sanjeev during the contract review.

## Identity and lifecycle

- Source listing identity is `(source, board_id, external_id)` and is unique.
- Cross-source fuzzy matches set `likely_duplicate`; records are retained.
- Exact company and location are required before title similarity is considered. Known different teams/departments prevent a match.
- At successful refresh start, existing active rows on that board are marked stale only if their `last_seen_at` predates the refresh. Failed boards are not used to mark rows stale.
- All jobs are public shared records and have no `user_id`.

## Mock/live milestones

Mock mode supplies one predictable board example per ATS and local normalizer output. The first live run should use five approved boards, inspect field quality and provider responses, then expand to twenty after the mentor reviews the results. Do not describe those live milestones as completed until a PostgreSQL environment, normalizer endpoint, and approved board list are available.
