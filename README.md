# TravelOps Lite - Travel Booking & Escalation Management System

TravelOps Lite is a small, portfolio-ready travel operations dashboard. It demonstrates how an operations team can track booking fulfilment, supplier follow-ups, vouchers, and customer complaints in one simple tool.

> This is a synthetic-data demonstration. Every booking, customer, supplier, and complaint in the repository is fictional.

## Business problem

Travel operations teams often coordinate bookings, payments, supplier confirmations, vouchers, and customer issues in spreadsheets or messages. That makes overdue follow-ups easy to miss. TravelOps Lite provides a single operational view with simple CSV storage, status-based reporting, and operator-reviewed escalation support.

## Features

- Dashboard with live booking metrics, pending supplier/voucher counts, recent bookings, and Plotly charts.
- Searchable and filterable booking table; add bookings and update booking, payment, voucher, and supplier-confirmation statuses.
- CSV persistence: updates remain after application restart.
- Customer complaint logging linked to a booking.
- Clearly labelled **rule-based automation**, using keywords to suggest a complaint category, priority, next action, and response draft.
- Operator review and editing for classifications, priorities, actions, response drafts, and ticket status.
- Demonstration SLA: unresolved tickets become overdue after 24 hours.
- Downloadable booking, supplier, voucher, and unresolved-complaint reports in CSV and Excel.
- Reproducible seed script that creates 50 fictional bookings and 15 fictional complaints.
- Business Impact & Performance Evaluation page with operational risk detection, KPI definitions, manual benchmarking, rule-based classification evaluation, and a multi-sheet Excel report.

## Technology stack

- Python
- Streamlit
- Pandas
- Plotly
- CSV files
- OpenPyXL for Excel export

## Public demo mode

The published Community Cloud application is intentionally read-only. Each browser visitor has an isolated Streamlit session, and the server rejects persistent booking, ticket, benchmark, and label changes unless `TRAVELOPS_ALLOW_WRITES=true` is explicitly configured by an operator. This protects the shared synthetic CSV dataset from anonymous changes.

For local operator editing only, set the environment variable before starting Streamlit:

```powershell
$env:TRAVELOPS_ALLOW_WRITES = "true"
python -m streamlit run app.py
```

Do not add this variable to Community Cloud. Leaving it unset keeps the public demo read-only.

## Simple architecture

```text
app.py        Streamlit pages and user interactions
utils.py      CSV storage, validation, SLA logic, exports, rule-based triage
seed_data.py  Reproducible fictional dataset generator
data/*.csv    Persistent application data
evaluation.py Business-impact, KPI, risk, benchmark, and evaluation calculations
```

Technical references: [code-quality audit](docs/CODE_QUALITY_REPORT.md), [security policy](SECURITY.md), [deployment guide](docs/DEPLOYMENT.md), and [change log](CHANGELOG.md).

The application deliberately uses no database, authentication, Docker, React, or external service. This keeps the code easy to read and suitable for a two-hour internship portfolio project.

`app.py` calls presentation helpers for booking creation/updates, ticket review, benchmarks and evaluation. `evaluation.py` and `seed_data.py` depend on `utils.py`; `utils.py` does not import the UI. Runtime dependencies remain Streamlit, Pandas, Plotly and OpenPyXL. Ruff, Pytest and pip-audit are development tools in `requirements-dev.txt`.

## Installation and launch

From the project folder, create the virtual environment, install requirements, seed the demo data, and launch Streamlit. Using the virtual-environment executable directly avoids accidentally running a different global Python installation.

```text
git clone https://github.com/roy-a11y/travelops-lite.git
cd travelops-lite
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

macOS/Linux:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Open the local address shown by Streamlit, normally `http://localhost:8501`.

## Synthetic dataset

The supplied datasets are ready to use. `seed_data.py` uses fixed seeds and a fixed reference timestamp (27 November 2026, 12:00 India time), so generated bookings and tickets are reproducible. Run `python seed_data.py` only to initialize absent files. It refuses to overwrite any existing booking or ticket file. An intentional reset requires `python seed_data.py --reset`; both original files are backed up under `backups/` first. Reset never changes benchmark results or reviewed classification labels.

Synthetic tickets reference existing bookings, start after the booking date, and resolved examples have positive resolution durations. Issued vouchers require supplier confirmation. Confirmed bookings may still have pending payment or vouchers as deliberate operational follow-up examples. Dates stay fixed: SLA flags age naturally as the current date advances.

## Measured outcomes and screenshots

There are currently no saved business benchmark observations in `data/benchmark_results.csv`, so this project does not claim a measured time-saving outcome. The application calculates results only from timings manually entered by an operator.

No screenshots have been committed yet. The `assets/screenshots/` directory is reserved for authentic screenshots captured from the running application. Do not add generated, altered, or third-party screenshots.

## Streamlit Community Cloud

This repository is prepared for Streamlit Community Cloud using the `main` branch and `app.py` entry point. Select **Python 3.12** in the deployment dialog's Advanced settings. The runtime dependencies are in the root `requirements.txt`; no Linux system packages or environment secrets are required.

Community Cloud is Debian Linux, so the application avoids Windows-specific package dependencies and uses `pathlib` paths. The Community Cloud platform currently overrides some server options, including XSRF configuration. Local `config.toml` keeps CORS and XSRF protections enabled; public demo mode removes anonymous write operations as an additional safeguard. See [deployment guide](docs/DEPLOYMENT.md) for the manual browser steps.

Live demo: [travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app](https://travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app/). The public endpoint returned HTTP 200 during release verification on 28 November 2026. Interactive browser checks should also be repeated after future deployments.

## Important limitations

- CSV files are appropriate for a personal demonstration, not concurrent production users.
- Keyword rules are deliberately simple and are not AI classification.
- The app creates response drafts only. It never sends messages, approves refunds, or changes a supplier booking.
- The 24-hour SLA is a documented demonstration rule, not a claimed business policy.
- Production use would require authentication, a database, role permissions, audit logging, secure integrations, and stronger validation.

## Business Impact

The **Business Impact & Performance Evaluation** page turns the existing booking and complaint records into transparent operational indicators. It highlights bookings with pending vouchers close to travel, completed payments that lack supplier confirmation, escalated bookings, and unresolved complaints that breach the demonstration 24-hour SLA. It also lists eligible fully complete bookings as normal operational records.

The KPI table explains each denominator. Booking confirmation, pending voucher, and supplier confirmation rates use all bookings as their denominator. Open means any ticket not Resolved; overdue means unresolved and older than 24 hours. Average resolution time and SLA compliance use only resolved tickets with valid `created_at <= resolved_at <= now`. Missing, malformed, reversed or future timestamps are excluded. Zero denominators show N/A rather than 0%.

### Date and timestamp assumptions

- `travel_date` is date-only. Today or tomorrow triggers the conservative near-travel voucher rule; this can cover more than 24 exact hours and is not an exact departure-time prediction. Past travel dates do not trigger it.
- Naive legacy timestamps are interpreted in Asia/Kolkata. Timestamps with offsets are converted to that same timezone.
- `resolved_at` is set on transition to Resolved and preserved when editing a resolved ticket. Reopening clears it. A later resolution is measured from the original creation time, so reopened time counts toward the SLA; the app does not keep a per-cycle audit history.
- Legacy CSVs are backed up before adding an empty `resolved_at` column. Historical resolution times are not inferred from `updated_at`. Old resolved records without reliable timestamps remain excluded even if their notes are later edited.
- Unresolved tickets become overdue strictly after 24 hours; a resolution at exactly 24 hours meets the SLA. Resolved tickets that took longer than 24 hours lower the resolution SLA compliance rate but are not counted as overdue unresolved tickets.
- Multiple risks are retained, ordered deterministically: Critical, High, SLA breached, Open complaint, Needs review, Normal, then booking ID. A booking with any unresolved complaint cannot be Normal. High-priority operational work is listed before breached complaints; this is a demonstration queue policy.
- The SLA is a 24-hour demonstration rule, not a claimed TravClan policy.

## Evaluation methodology

### Manual vs software-assisted benchmark

TravelOps Lite does not invent performance results. To run a benchmark yourself:

1. Choose one repeatable task, such as locating pending hotel vouchers.
2. Measure three trials of the task using a manual process (for example, a spreadsheet and notes), in minutes.
3. Measure the same task three times using the TravelOps Lite page, under comparable conditions.
4. Enter all six actual timings and a clear task name on the Business Impact page.
5. The app calculates the two averages, absolute time saved, and percentage time reduction, then saves the observation in `data/benchmark_results.csv`.

Use the same dataset, task definition, and start/stop point for all trials. Treat the output as your observed demonstration measurement, not a general performance claim.

For an exact task match, compare finding **all pending vouchers** in Excel (`voucher_status = Pending`) with the app's Reports > Pending Vouchers. A general search for "Pending" also matches payment/booking status and is not an equivalent voucher filter. Alternate the method order to reduce practice effects; verify both methods return the same IDs.

There were **zero saved benchmark observations at the November 2026 code audit**. No time-saving claim is available. Automated test timings are fixtures stored only in temporary directories. The UI rejects non-positive/non-finite measurements and blocks immediate repeats of the same six timings and task description within a session. Use a new experiment description for another intentional measurement. Negative savings are displayed if the software method is slower.

## Data integrity and security

- Read-modify-write operations hold an OS lock on a stable `.csv.lock` file. Writes use a temporary file in the same directory, flush it, and replace the original with `os.replace`. Temporary files are cleaned on failure. OS locks release when the process closes; lock files intentionally remain.
- Appends validate unique IDs. Updates re-read the file and compare the selected row with the form's original snapshot; a stale form must be refreshed instead of overwriting newer changes. Reviewed classification labels have the same conflict protection.
- Missing or zero-byte CSVs produce empty tables. Invalid schemas, duplicate IDs, unsupported status values, invalid booking amounts/dates and malformed files show a safe error without silently resetting data. Extra existing columns are retained. The only automatic schema migration adds `resolved_at` with a backup.
- Exports neutralize formula-like text beginning with `=`, `+`, `-`, `@`, tabs or carriage returns (including whitespace before formula prefixes). Numbers stay numeric and stored values are unchanged. CSV quoting alone is insufficient to prevent spreadsheet formula interpretation.
- Search treats special characters literally. Draft context includes booking ID, customer and complaint text. Operator edits survive unrelated reruns, but changed context regenerates suggestions.
- Local Streamlit configuration enables CORS and XSRF protections and hides detailed error displays. Community Cloud controls some server settings, so its platform behavior is documented in the deployment guide. Logs record transaction/schema events and exception types only, without customer values, complaint content or credentials.
- No hardcoded secrets or unsafe eval/exec/pickle/shell calls were found in application source during this audit. `.gitignore` excludes local environments, secrets, backups, temporary files and tool caches.

Locks coordinate app processes on the same machine. They cannot coordinate manual Excel edits, OneDrive replicas or other machines. Single-file writes are atomic, but a two-file seed reset is not a database transaction: restore the backed-up pair if interrupted. CSV storage is a local demonstration limitation, not a production concurrency solution.

## Testing and code quality

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pip_audit --progress-spinner off
.\.venv\Scripts\python.exe -m bandit -r app.py utils.py evaluation.py seed_data.py -q
```

Tests use Pytest temporary directories, including Streamlit AppTest form submissions and multi-process write checks. They never reset the real dataset. Regression coverage includes literal searches, empty/malformed CSVs, duplicate IDs, invalid inputs, atomic-write failures, locking, stale updates, safe spreadsheet exports, draft synchronization, ticket lifecycle, SLA boundaries, risk ordering, benchmark math, legacy migration and seed overwrite protection. See `docs/CODE_QUALITY_REPORT.md` for the audit results and remaining limits.

### Rule-based classification evaluation

`data/test_complaints.csv` contains 20 synthetic, travel-related complaint test cases. The page lets you review the expected category and priority labels, then compares the existing keyword-rule prediction with the expected category. Accuracy is the number of correct category predictions divided by all labelled test cases. This is rule-based evaluation only; no AI API is integrated.

## Evaluation limitations

- The risk rules are deterministic demonstrations, not a replacement for human operational judgement.
- A date-only travel field cannot represent an exact departure time, so the near-travel rule is deliberately conservative.
- Benchmark results depend on the operator, device, task definition, and sample size. Three trials are useful for a portfolio demonstration but not a statistical performance study.
- Classification accuracy is measured on a small synthetic dataset and does not establish real-world model quality.
- The project has not been deployed at TravClan and makes no claim about TravClan operational outcomes.

## Future AI integration

A production version could add human-in-the-loop AI to summarize complaint history, identify sentiment, recommend knowledge-base articles, and prioritise operational queues. Any AI recommendation should retain operator approval, confidence indicators, audit logging, and clear safeguards around refunds and customer communication.

## Interview questions and answers

### 1. What business value does TravelOps Lite provide?

It consolidates booking fulfilment and complaint follow-up into a shared operational view. The dashboard makes pending confirmations and vouchers visible, while the SLA flag helps an operator focus on unresolved customer issues before they are missed.

### 2. Why did you choose CSV instead of a database?

For an internship MVP, CSV makes the data model transparent and keeps the application easy to run locally. The storage functions are separated in `utils.py`, making a later move to a database straightforward without changing the page workflow.

### 3. How is complaint classification implemented safely?

It is explicitly rule-based keyword matching, not AI. The application creates editable suggestions only; the operator selects the final category, priority, status, action, and response. It cannot send a message or approve a refund.

### 4. How do you make sure changes are persistent and valid?

The booking form validates mandatory fields, duplicate IDs, positive amounts, and travel dates before saving. Valid changes are written to the project CSV files and reloaded on every Streamlit interaction.

### 5. How would you scale this for a travel company?

I would replace CSV storage with a relational database, add user roles and an audit trail, integrate supplier and CRM APIs, use a background job queue for reminders, and provide monitored human-reviewed AI assistance for classification and summarisation.

## Author and copyright

Created by Shamba Roy. Copyright (c) 2026 Shamba Roy. All Rights Reserved. See [LICENSE](LICENSE).
