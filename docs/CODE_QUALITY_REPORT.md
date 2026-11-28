# TravelOps Lite code quality and security audit

Audit date: 27 November 2026. Scope: existing local Streamlit portfolio project. This is a historical audit record; current verification status is maintained in [TESTING.md](TESTING.md).

## Outcome and data protection

The five-page UI, rule classifier, runtime stack and existing datasets were preserved. This is a tested local demonstration, not a claim of complete security or production readiness. No deployment to TravClan occurred.

The original audit was conducted before the first public release. The project is now a Git repository with a public GitHub release; this report does not claim that the historical audit itself performed that publication.

## Final engineering verification - 28 November 2026

The local virtual environment was rebuilt after its old Python 3.14 base interpreter became inaccessible. A user-local CPython 3.12.10 installation created `.venv\\Scripts\\python.exe`; the existing Python 3.14/MSYS installation was left unchanged and system PATH was not modified. Runtime and development dependencies installed with prebuilt wheels, and `pip check` found no broken requirements.

- Pytest: **46 passed, 0 failed, 0 skipped** (6.26 seconds).
- Ruff lint and formatting checks: passed; 16 files formatted.
- Python compilation: `app.py`, `utils.py`, `evaluation.py`, and `seed_data.py` compiled successfully.
- Streamlit: a temporary server on port 8504 returned `200 ok` from `/_stcore/health`; the home page also returned HTTP 200 with a Streamlit shell.
- pip-audit: no known dependency vulnerabilities.
- Bandit: 2 low-severity, high-confidence B311 findings, 0 medium, 0 high. Both identify the intentionally deterministic `random.Random` calls in `seed_data.py`; they support reproducible synthetic data and are not used for secrets or security-sensitive values. They were not suppressed.

No application-source, dataset, benchmark, or deployment changes were needed or made during this verification. See [TESTING.md](TESTING.md) and [TESTING_GUIDE.md](TESTING_GUIDE.md) for the current commands and results.

Before changes, all four CSV files were copied to `backups/audit-20261127-211720/data/`. The migration also made a separate timestamped ticket backup. A field-by-field comparison confirmed all original values remain: **51 bookings, 16 tickets, 20 classification cases**. Booking, test-label and benchmark files also match their original bytes. The ticket file has only one additional column, `resolved_at`, blank for all historical records. No historical resolution timestamp was invented. The benchmark file still contains **zero observations**.

## Findings and fixes

Severity describes impact within this local demonstration; these are not formal CVSS scores.

| Original issue | Severity | Root cause | Fix and location |
|---|---|---|---|
| Interrupted writes could truncate CSVs | High | Direct `to_csv` overwrite | `utils._atomic_write`: sibling temp file, flush/fsync, `os.replace`, failure cleanup |
| Concurrent saves could lose another session's work | High | Whole snapshots saved without locks | `file_lock`, `mutate_csv`, `append_record`, `update_record`; fresh read under an OS lock and stale-row checks |
| User text could become spreadsheet formulas | High | Raw user fields exported | `sanitize_export`, `csv_bytes`, `excel_bytes`, `business_impact_excel_bytes`; text prefixes escaped on export only |
| Duplicate IDs/corrupt schema could enter storage | High | Validation only in some forms; silent missing-column fill | `validate_frame`, `validate_booking`; reject duplicate IDs, invalid statuses, non-finite amounts, malformed schema, bad dates |
| Seed command overwrote both data files | High | Unconditional reset | `seed_sample_data`: explicit `--reset`, backups, locks; benchmark and test-label data untouched |
| Searches such as `[` crashed or matched unintended patterns | Medium | Pandas default regex searches | `literal_search` with `regex=False` and null-safe text |
| Drafts retained another customer's details | Medium | Cached suggestions unrelated to selected booking | `sync_complaint_draft`: context includes ID, customer and complaint; booking changes also clear complaint text |
| Changing notes changed resolution duration | Medium | `updated_at` treated as a resolution timestamp | Dedicated `resolved_at`, transition handling and eligible-resolution KPIs |
| Seeded resolved tickets misleadingly had zero-hour duration | Medium | Creation and update timestamps identical | Fixed reference time, positive seeded resolution intervals, creation on/after booking date |
| Bookings with recent unresolved complaints appeared Normal | Medium | Only overdue tickets blocked Normal | All unresolved complaints block Normal; explicit Open complaint and Needs review levels |
| Invalid timestamps could imply SLA compliance | Medium | Non-overdue treated as within SLA; mixed timezone assumptions | Unknown flag; Asia/Kolkata normalization; invalid/future/reversed resolutions excluded |
| Empty classification dataset could crash result filtering | Medium | Empty DataFrame lacked output columns | `evaluate_classification` always returns the declared output schema |
| Invalid benchmark arrays and non-finite numbers were accepted by helpers | Medium | Validation only partly in UI | `benchmark_record` validates task, exactly three trials/method and finite positive timings |
| Accidental repeat saves and disappearing success notices | Low | Forms retained inputs; success lost on rerun | Booking form revision reset, ticket form reset, benchmark submission signature, notices retained across reruns |
| Long page functions and duplicated constants | Low | Presentation and operations mixed | Extracted booking, ticket-review, benchmark, classification and workbook UI helpers; shared constants in `utils.py` |

## Storage and security implementation

All application edits now use read-modify-write transactions with OS locks (Windows `msvcrt`, POSIX `flock`). The stable lock files are not deleted, avoiding lock-inode replacement races. Locks coordinate cooperating processes on one machine; a five-second timeout produces a safe retry message. Manual Excel edits and remote OneDrive sync do not participate in these locks.

Atomic replacement protects a single CSV from partial writes. Schema migration validates the old schema, backs up original bytes, and adds only the missing resolution column. Extra existing columns are retained. A malformed CSV is never silently reset. Missing and zero-byte datasets are represented as empty tables.

Export escaping is applied to copies. Formula-like strings with `=`, `+`, `-`, `@`, tab/carriage-return/newline prefixes or leading whitespace before a formula prefix are escaped. Numeric amounts and calculated savings remain numbers, including legitimate negative savings. Existing stored data is unchanged.

Code inspection found no hardcoded credentials or unsafe eval/exec/pickle/shell execution in application source. The only HTML rendering is fixed application CSS, not user input. UI exceptions show safe validation messages or a generic operation error; logs include event/exception types without record contents. Local Streamlit configuration enables CORS and XSRF protections and hides detailed error displays. `.gitignore` excludes backups, environment files, secrets, lock/temp files and caches.

`pip-audit --progress-spinner off` reported **No known vulnerabilities found** in the installed environment. `pip check` reported **No broken requirements found**. This is a point-in-time advisory check, not proof that dependencies are vulnerability-free. Tested runtime versions: Streamlit 1.67.0, Pandas 2.3.3, Plotly 6.9.0, OpenPyXL 3.1.5, on Windows CPython 3.14.3. Minimum versions now match used Streamlit/Pandas APIs. Development-only Ruff, Pytest and pip-audit are listed separately.

## Business logic decisions

- Ticket resolution time is set when moving into Resolved, preserved while editing an already resolved ticket, and cleared on reopening. Re-resolution measures from original creation; there is no separate lifecycle history.
- Historical missing resolution timestamps stay unknown. These records are excluded from average duration and SLA compliance, so those cards currently show N/A for the preserved dataset.
- A valid eligible resolution satisfies `created_at <= resolved_at <= now`. SLA compliance is eligible resolutions completed within 24 hours divided by all eligible resolutions. Open overdue tickets are a separate count; resolved late tickets lower compliance but are not open overdue work.
- The date-only voucher rule uses today/tomorrow as a conservative calendar proxy, potentially more than 24 actual hours. Exact departure timestamps would be needed for a precise 24-hour rule.
- All issues remain visible. Stable ordering is Critical, High, SLA breached, Open complaint, Needs review, Normal, then booking ID. Recent unresolved complaints cannot be marked Normal.
- Rates with no eligible denominator are N/A. Zero counts remain zero. Benchmark savings can be negative and are never clamped to manufacture improvement.
- The existing classifier rules and manually reviewed labels were preserved. The small synthetic evaluation is not evidence of real-world AI performance.

## Verification

The Pytest suite contains **46 passing tests, 0 failures** after the fixes. Fixtures and all destructive/failure scenarios use temporary directories. Test-only benchmark numbers never enter `data/benchmark_results.csv`. The concurrent-write test uses portable threaded contention; Windows process spawning was not reliable from the temporary runner used by this environment.

Coverage includes literal special-character searches; missing, empty and malformed CSVs; duplicate booking/ticket IDs; invalid amounts/dates/statuses; serialization and replacement failures preserving original bytes; concurrent updates and lock timeouts; stale-update conflicts; CSV/Excel formula handling and numeric preservation; draft invalidation, booking changes and operator-edit retention; resolution/reopening lifecycle; SLA boundary/timezone handling; risk ordering; valid/invalid benchmark inputs; empty evaluation filtering; schema migration and backup; reproducible seeds, explicit-reset protection, and public read-only demo mode.

Streamlit AppTest verifies all five pages with temporary data, creation and update of a booking, complaint classification and creation, ticket resolution, all four standard report modes, benchmark save/repeat prevention, and empty-data navigation. Workbook tests read actual XLSX bytes with OpenPyXL and check spreadsheet cell types and sheet count. Tests verify server-side report rendering/serialization; they do not automate a browser's Save As dialog.

Additional read-only AppTest verification loaded all five pages against the preserved actual dataset and confirmed the dashboard total of 51. Startup was verified on `http://127.0.0.1:8502`; both `/` and `/_stcore/health` returned HTTP 200, with health content `ok`.

Ruff lint passed with no suppressed findings. Ruff formatting checks passed for the project. An initial test selector incorrectly selected the evaluation radio instead of sidebar navigation; selecting widgets by label fixed the harness. A Pandas empty-frame concatenation warning was fixed by directly returning the first validated row. The final suite has no warning summary.

## Files changed

- `app.py`: smaller UI helpers, safe transactions, literal search, draft state and notices.
- `utils.py`: locking, atomic writes, migration, validation, timezone/SLA helpers, export sanitization.
- `evaluation.py`: resolution-based KPIs, deterministic risk presentation, safe/empty evaluation and benchmark checks.
- `seed_data.py`: reproducible coherent data, protected reset and backups.
- `data/tickets.csv`: backward-compatible empty `resolved_at` column only.
- `.streamlit/config.toml`, `.gitignore`, `requirements.txt`: local-only server, error display, exclusions, API-compatible minimums.
- New `requirements-dev.txt`, `pyproject.toml`, `tests/test_regressions.py` and this report; updated `README.md`.
- Later release documentation: `ARCHITECTURE.md`, `API_REFERENCE.md`, `CONFIGURATION.md`, `DATA_DICTIONARY.md`, and `TESTING.md`.

## Remaining limits and publishing recommendation

CSV is not appropriate for production-scale concurrent access. Atomicity is per file, not across a paired seed reset; originals are backed up for recovery. External edits and sync services can bypass locks. There is no authentication, access control, encryption at rest, immutable audit trail or retained ticket-resolution history. Some migrated records lack historical timing evidence. The rule classifier has keyword ambiguities and is only evaluated on a small synthetic set. Automated UI checks do not substitute for cross-browser visual testing or penetration testing.

The source is suitable for a portfolio demonstration after reviewing the data you intend to publish. The initial release is publicly available at [GitHub](https://github.com/roy-a11y/TravelOps-Lite), and the public Streamlit endpoint is [live](https://travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app/). The endpoint returned HTTP 200 on 28 November 2026; this does not replace interactive visual and feature checks. Continue to exclude local backups and environments, keep the MIT License, and do not present the app as production-ready or deployed at TravClan.

For future production deployment, evaluate a transactional database, authentication/roles, audited ticket transitions, managed backups, exact travel timestamps, a broader independently labelled evaluation dataset and repeatable dependency scanning. None of that infrastructure was introduced in this audit.
