# Testing guide

Use the project-local Python environment from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m bandit -r app.py utils.py evaluation.py seed_data.py -q
.\.venv\Scripts\python.exe -m pip_audit --progress-spinner off
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m py_compile app.py utils.py evaluation.py seed_data.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The public application is read-only by default. To test local write workflows, set `TRAVELOPS_ALLOW_WRITES=true` only for a controlled local session; do not use it on the public deployment.

## Latest verified results

The 28 November 2026 Python 3.12.10 verification ran 46 tests: 46 passed, 0 failed, and 0 skipped. Ruff linting and formatting passed. `pip-audit` found no known vulnerabilities. Bandit reported two low-severity B311 warnings for deterministic synthetic-data seeding; they remain unsuppressed. A temporary local Streamlit instance passed health and home-page HTTP checks.

Tests use temporary data directories and do not reset the tracked CSV datasets. See [TESTING.md](TESTING.md) for full result details and [SECURITY.md](../SECURITY.md) for security scope.
