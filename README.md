# CareerIntel Round 2 - Job Connector Project

CareerIntel collects public job postings from Greenhouse, Lever, and Ashby boards. It cleans and standardizes each posting, sends job text to Mathan's normalizer, saves results in PostgreSQL, and displays active jobs in a searchable website.

This guide explains the project, setup, and the separate commands for running Mathan's normalizer and your CareerIntel collector and website on Windows with PowerShell.

## Round 2 goals

The Round 1 feedback identified incomplete job fields, old postings remaining active, possible duplicate listings, and the need to keep same-title jobs separate when their locations or teams differ. Round 2 addresses these by:

- Collecting currently published postings from configured public Greenhouse, Lever, and Ashby boards.
- Preserving source details such as job title, company, location, salary, employment type, department, team, and description when available.
- Passing job text and source metadata to Mathan's normalizer to extract structured requirements and priority.
- Leaving fields unknown when the source and normalizer provide no evidence.
- Updating existing records on reruns, identifying likely duplicate openings, and preserving different locations or teams.
- Marking missing postings stale only after that company's board was fetched successfully.
- Isolating board errors so one unavailable board does not stop all other boards.

## Project contents

| File | Purpose |
|---|---|
| `company_boards.json` | The configured public companies and their ATS board IDs. The current list has 20 boards: 5 Greenhouse, 8 Lever, and 7 Ashby. |
| `collectors.py` | Calls the three public job feed formats, cleans descriptions, and maps postings into the shared job format. Lever is read in pages. |
| `normalizer_client.py` | Calls Mathan's `/v1/jobs/normalize` API and converts its output for this project. |
| `job_contract.py` | Defines validation and canonical fields, including requirements and duplicate identity hints. |
| `database.py` | Creates and accesses the PostgreSQL tables; saves, searches, and updates jobs; marks stale jobs. |
| `main.py` | Runs a sync across configured boards and writes `outputs/latest_sync_report.json`. |
| `app.py` | Runs the CareerIntel website and JSON API. |
| `templates/` and `static/` | HTML pages and styling for the dashboard and job details. |
| `openapi.yaml` | API endpoint documentation. |
| `.env` | Local database and service settings. Keep this local; do not share or commit passwords or tokens. |

## Requirements

- Windows and PowerShell (the integrated VS Code terminal is fine).
- Python 3.10 or newer.
- PostgreSQL running locally, with a database named `careerintel`.
- Mathan's normalizer project installed and running for structured requirements.
- Internet access for the public job board feeds.

## One-time setup for your CareerIntel project

Open this folder in VS Code:

```text
C:\Users\yokesh\OneDrive\Desktop\PG\Internship\CareerIntel_Poc
```

Open **Terminal > New Terminal**. From the project folder, create and activate the project's virtual environment and install its dependencies if you have not already done so:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a PostgreSQL database named `careerintel` in pgAdmin if it does not exist. Edit the `DATABASE_URL` line in `.env` with your PostgreSQL username and password. Example format:

```env
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/careerintel
```

Do not include angle brackets. If the password contains reserved URL characters, encode them in the URL.

For a real collection run, confirm these `.env` settings:

```env
CAREERINTEL_MOCK_MODE=false
MATHAN_NORMALIZER_URL=http://127.0.0.1:8000/v1/jobs/normalize
```

Keep the other `.env` values such as the database URL and admin token. The mock mode must be false to call Mathan and the live public feeds.

Initialize the tables once after PostgreSQL is running:

```powershell
python -c "from database import initialize_database; initialize_database()"
```

## Run both projects at the same time

The normalizer and the job connector are separate programs. Start them in separate VS Code windows or terminals. Keep Mathan's service running while CareerIntel performs a sync.

### Terminal 1 - start Mathan's normalizer

Open a new VS Code window using **File > New Window**, then choose **File > Open Folder** and select Mathan's nested project folder:

```text
C:\Users\yokesh\OneDrive\Desktop\PG\Internship\mathan's file\CareerIntel_resumeAnalysis-main\CareerIntel_resumeAnalysis-main
```

Open a terminal in that window and run these commands for the first-time setup:

```powershell
Set-Location -LiteralPath "C:\Users\yokesh\OneDrive\Desktop\PG\Internship\mathan's file\CareerIntel_resumeAnalysis-main\CareerIntel_resumeAnalysis-main"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Leave this terminal open. Check the service by opening this address in a browser:

```text
http://127.0.0.1:8000/health
```

Expected response:

```json
{"status":"healthy"}
```

The API docs are available at `http://127.0.0.1:8000/docs`. The normalizer endpoint is `POST /v1/jobs/normalize`.

If you already created Mathan's `.venv`, skip the `venv` creation and package installation commands. Start the API with the final command above.

### Terminal 2 - sync jobs into CareerIntel

Return to the CareerIntel VS Code window and open a second terminal. Run:

```powershell
Set-Location "C:\Users\yokesh\OneDrive\Desktop\PG\Internship\CareerIntel_Poc"
.\venv\Scripts\python.exe -c "from main import run_collection; run_collection(20)"
```

This tries all 20 configured boards. Progress is printed by company. Each board can have many jobs, no current jobs, or a feed failure. The latest results are written to:

```text
outputs\latest_sync_report.json
```

### Terminal 3 - start the CareerIntel website

After the sync has completed, open another terminal in the CareerIntel folder and run:

```powershell
Set-Location "C:\Users\yokesh\OneDrive\Desktop\PG\Internship\CareerIntel_Poc"
.\venv\Scripts\python.exe app.py
```

Open the website at `http://127.0.0.1:5000`. The dashboard shows configured companies and how many currently have active jobs. The search page shows 20 jobs per page; use its pagination to see more. Keep PostgreSQL running while using the site.

To stop a running service, focus its terminal and press **Ctrl+C**. To refresh jobs later, keep Mathan's service running and repeat the sync command in Terminal 2.

## Verify a normalizer request before a full sync

Use this from the CareerIntel terminal to send one small sample request:

```powershell
Set-Location "C:\Users\yokesh\OneDrive\Desktop\PG\Internship\CareerIntel_Poc"
.\venv\Scripts\python.exe -c "import requests; r=requests.post('http://127.0.0.1:8000/v1/jobs/normalize',json={'text':'Senior Data Scientist\nRequirements:\n- 5 years of Python experience.','job_id':'careerintel-check','source_meta':{'title':'Senior Data Scientist','company':'Example Co','location':'Remote'}},timeout=15); print('Status:',r.status_code); print(r.text)"
```

The expected status is `200`, and the response should include a requirements list. If this check returns `422` or another error, read the response detail before running a full sync.

## Read the latest sync report

After a sync finishes, run:

```powershell
Set-Location "C:\Users\yokesh\OneDrive\Desktop\PG\Internship\CareerIntel_Poc"
$report = Get-Content .\outputs\latest_sync_report.json -Raw | ConvertFrom-Json
$report | Format-List boards, jobs_seen, inserted, updated, stale, normalization_failures
$report.errors
$report.board_results | Select-Object company, source, status, jobs_seen, reason
```

Interpret the results this way:

- `boards` is the number of configured boards attempted.
- `jobs_seen` is the number of postings returned by those feeds in this run.
- `inserted` and `updated` describe database writes. Existing jobs commonly count as updated on reruns.
- `stale` is the number of previously active records no longer present on successfully fetched feeds.
- `normalization_failures` counts postings not normalized by Mathan during the run.
- `errors` contains board-level failures. A successful board with `jobs_seen` equal to zero returned no postings at sync time.

The latest verified report in this project recorded 20 boards attempted, 4,968 jobs seen and updated, one stale listing, zero normalization failures, and zero board errors. Spotify returned no jobs in that run. New runs may produce different totals.

## Website and API

- `GET /` displays the dashboard, job search, and filters.
- `GET /job/<id>` displays a saved job.
- `GET /health` reports whether the CareerIntel website process is responding.
- `GET /api/v1/jobs` returns active jobs. It supports `q`, `source`, `company`, `location`, `page`, and `limit` query parameters; maximum limit is 100.
- `POST /admin/sync` runs a protected sync. It requires `Authorization: Bearer <CAREERINTEL_ADMIN_TOKEN>`.

The website's `/health` route only checks the web process. To check Mathan's API, use `http://127.0.0.1:8000/health`.

## Troubleshooting

### `No module named 'app'` when starting Mathan's service

The terminal is not in the nested Mathan project folder. Run the `Set-Location -LiteralPath` command in Terminal 1, then start Uvicorn from that folder.

### `.venv\Scripts\Activate.ps1` cannot be found

The Mathan project did not have a virtual environment yet. Use the first-time setup commands above to create `.venv` and install its requirements, or run the API with `.\.venv\Scripts\python.exe` after creating it.

### Normalizer returns HTTP 422

Read the response body or the Mathan terminal output for the reason. Confirm the endpoint receives `text`, `job_id`, and `source_meta`, and restart Uvicorn after changing Mathan's code. The function signature must accept `source_meta` if the endpoint passes that argument.

### `normalization_failures` is nonzero

Check that Mathan's service is running, its health URL responds, `.env` has the correct `MATHAN_NORMALIZER_URL`, and `CAREERINTEL_MOCK_MODE=false`. Then test one normalizer request before retrying all boards.

### A company count is less than 20

The configured company count and the count of companies with active jobs are different. Check `boards` and `board_results` in the sync report. A board that returns zero current postings is not necessarily broken.

### PostgreSQL connection error

Start the PostgreSQL Windows service, confirm the `careerintel` database exists, and check the `DATABASE_URL` in `.env`. Do not paste database passwords into messages or reports.

## Data and operating notes

The collectors only retrieve jobs exposed by public board feeds. They do not use private APIs or bypass login restrictions. Job feeds can change between syncs. Requirements and derived fields should be reviewed for accuracy, especially when presenting them to users. Observe each provider's public API documentation, terms, and rate limits.

For repeated automatic refreshes, `scheduler.py` can run as a separate process. The default interval is six hours, configurable with `SYNC_INTERVAL_SECONDS`. For a student project demo, a manual sync is usually easier to monitor.
