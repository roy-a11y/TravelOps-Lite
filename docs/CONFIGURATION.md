# Configuration and deployment

## Runtime dependencies

`requirements.txt` defines the runtime ranges:

| Package | Requirement |
| --- | --- |
| Streamlit | `>=1.49,<2.0` |
| Pandas | `>=2.1,<3.0` |
| Plotly | `>=5.0,<7.0` |
| OpenPyXL | `>=3.1,<4.0` |

`requirements-dev.txt` additionally lists Pytest, Ruff, Bandit, and pip-audit. `pyproject.toml` sets Ruff to Python 3.11 syntax with a 100-character line length and configures Pytest to use `tests/`.

## Application settings

| Source | Setting | Actual value/default | Effect |
| --- | --- | --- | --- |
| `.streamlit/config.toml` | `theme.primaryColor` | `#0F766E` | Teal accent. |
| `.streamlit/config.toml` | `theme.backgroundColor` | `#FFFFFF` | White page background. |
| `.streamlit/config.toml` | `theme.secondaryBackgroundColor` | `#F0FDFA` | Pale teal secondary background. |
| `.streamlit/config.toml` | `theme.textColor` | `#134E4A` | Dark teal text. |
| `.streamlit/config.toml` | `server.headless` | `true` | Starts Streamlit without opening a browser automatically. |
| `.streamlit/config.toml` | `server.enableCORS` | `true` | Enables Streamlit CORS protection locally. |
| `.streamlit/config.toml` | `server.enableXsrfProtection` | `true` | Enables Streamlit XSRF protection locally. |
| `.streamlit/config.toml` | `client.showErrorDetails` | `none` | Avoids showing detailed exception information in the UI. |
| `utils.py` | file-lock timeout | `5.0` seconds | A busy CSV produces a retry message. |
| `seed_data.py` | `RANDOM_SEED` | `20261127` | Reproducible synthetic records. |
| `seed_data.py` | generator reference time | `2026-11-27 12:00:00` | Reproducible ticket timestamps. |

## Environment variable

| Variable | Default | Accepted enabling values | Purpose |
| --- | --- | --- | --- |
| `TRAVELOPS_ALLOW_WRITES` | disabled | `1`, `true`, `yes` (case-insensitive) | Allows persistent local CSV writes. Any other value, including unset, is read-only. |

Use it only for a controlled local operator session:

```powershell
$env:TRAVELOPS_ALLOW_WRITES = "true"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Paths and deployment

The app derives `ROOT` from `Path(__file__).parent`; it has no hard-coded Windows paths. Its CSV paths are `data/bookings.csv`, `data/tickets.csv`, `data/benchmark_results.csv`, and `data/test_complaints.csv`.

The live deployment is [travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app](https://travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app/). Deploy from `main` using `app.py` and Python 3.12 in Streamlit Community Cloud. Do not configure secrets or `TRAVELOPS_ALLOW_WRITES` there.

The repository includes a Python 3.11 Bookworm dev container. Its attach command is `streamlit run app.py`, so it uses the repository Streamlit security settings rather than disabling CORS or XSRF protections.

## Data initialization

The tracked CSVs are already populated. `python seed_data.py` refuses to overwrite booking/ticket files. `python seed_data.py --reset` explicitly backs up and replaces only booking and ticket files; it does not write benchmark or test-complaint files.

See [deployment details](DEPLOYMENT.md) and [security policy](../SECURITY.md).
