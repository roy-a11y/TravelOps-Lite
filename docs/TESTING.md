# Testing evidence

## Final engineering verification - 28 November 2026

| Check | Result | Evidence |
| --- | --- | --- |
| Python runtime | Passed | `.venv\\Scripts\\python.exe` uses CPython 3.12.10. |
| Dependency installation | Passed | Runtime and development requirements installed with prebuilt wheels; `pip check` reported no broken requirements. |
| Pytest | Passed | **46 passed, 0 failed, 0 skipped** in 6.26 seconds. |
| Ruff lint | Passed | `ruff check .` returned `All checks passed!`. |
| Ruff formatting | Passed | `ruff format --check .` reported 17 files already formatted. |
| Python syntax compilation | Passed | `python -m py_compile app.py utils.py evaluation.py seed_data.py` completed without output. |
| Bandit | Findings reviewed | 2 low-severity, high-confidence B311 findings in `seed_data.py` for deterministic `random.Random`; 0 medium and 0 high. No finding was suppressed. |
| pip-audit | Passed | `No known vulnerabilities found`. |
| Streamlit startup | Passed | Temporary local server on port 8504 returned health `200 ok`; `/` returned HTTP 200 and a Streamlit shell. |
| Local Markdown links | Passed | Relative links resolve to tracked repository files. |
| Public Markdown links | Passed | GitHub repository, Streamlit app, and Streamlit Community Cloud URLs each returned HTTP 200. |
| Mermaid diagrams | Source checked | The diagrams use standard Mermaid flowchart/sequence syntax; visually review them in GitHub after publishing. |

The old Python 3.14 virtual environment referenced an inaccessible base interpreter. It was safely replaced with a project-local Python 3.12 virtual environment. Source files, datasets, documentation, Git history, and the Cloud deployment were not changed during that repair.

## Run checks in a working environment

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m bandit -r app.py utils.py evaluation.py seed_data.py -q
.\.venv\Scripts\python.exe -m pip_audit --progress-spinner off
```

Tests use temporary directories and do not reset tracked datasets. Coverage includes literal special-character search, malformed CSVs, duplicate IDs, invalid input, failed/locked writes, spreadsheet formula escaping, complaint-draft state, ticket lifecycle, SLA boundaries, risk ordering, benchmark validation, migration, seed reset protection, and public read-only controls.

## Current data-backed evaluation

- Saved benchmark observations: **0**. No time-saving claim is documented.
- Rule-classification cases: **20** synthetic cases.
- Category result: **19 correct / 20 (95.0%)**. `TEST-014` expects `General Inquiry` but the current rules predict `Supplier Delay`.

This is a deterministic keyword-rule check against synthetic labels, not AI-model or real-world accuracy evidence.
