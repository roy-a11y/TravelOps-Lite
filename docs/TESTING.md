# Testing evidence

## Latest verification attempt - 28 November 2026

| Check | Result | Evidence |
| --- | --- | --- |
| Ruff lint | Passed | `ruff check .` returned `All checks passed!`. |
| Ruff formatting | Passed | `ruff format --check .` reported 16 files already formatted. |
| Python syntax compilation | Passed | `python -m py_compile app.py utils.py evaluation.py seed_data.py` completed without output. |
| Pytest | Not executed | The checked-in `.venv` launcher points to a Python 3.14 executable that this environment cannot execute (`Access is denied`). No new test count is claimed. |
| Bandit | Not executed | The same broken virtual-environment launcher prevents it starting. |
| pip-audit | Not executed | The same broken virtual-environment launcher prevents it starting. |
| Local Markdown links | Passed | Relative links resolve to tracked repository files. |
| Public Markdown links | Passed | GitHub repository, Streamlit app, and Streamlit Community Cloud URLs each returned HTTP 200. |
| Mermaid diagrams | Source checked | The diagrams use standard Mermaid flowchart/sequence syntax; visually review them in GitHub after publishing. |

The code-quality audit records a historical local run of **46 passing Pytest tests and zero failures** on 27 November 2026. It is historical evidence, not a replacement for rerunning tests after repairing the environment.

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
