# TravelOps Lite

TravelOps Lite is a synthetic-data Streamlit prototype for travel operations: booking follow-up, supplier coordination, voucher tracking, customer escalations, and operational reporting.

[Live demo](https://travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app/) | [Technical documentation](docs/ARCHITECTURE.md) | [API reference](docs/API_REFERENCE.md) | [Data dictionary](docs/DATA_DICTIONARY.md)

> All customers, suppliers, bookings, and complaints in this repository are fictional. The public demo is read-only.

## Why it exists

Travel teams can miss voucher, supplier-confirmation, and complaint follow-ups when operational work is scattered across spreadsheets and messages. This project puts those items into a single, beginner-friendly dashboard without claiming to be a production booking platform.

## What it does

- Displays booking volumes, statuses, pending confirmations/vouchers, and open complaints.
- Searches and filters bookings using literal text (special characters are safe).
- Suggests complaint category, priority, next action, and draft reply using transparent keyword rules; an operator must review it.
- Flags a demonstration 24-hour complaint SLA and booking-operation risks.
- Downloads sanitized CSV and Excel reports.
- Provides KPI definitions, risk assessment, a manual three-trial benchmark workflow, and a 20-case rule-evaluation dataset.

## Screenshot

The public Customer Support & Escalations page clearly labels the rule-based workflow and read-only demo mode.

![Customer Support & Escalations page in public demo mode](assets/screenshots/customer-support-public-demo.png)

## Architecture

```mermaid
flowchart LR
    UI[app.py<br/>Streamlit UI] --> U[utils.py<br/>validation, storage, SLA, exports]
    UI --> E[evaluation.py<br/>KPIs, risks, benchmarks]
    E --> U
    S[seed_data.py<br/>synthetic-data generator] --> U
    U <--> D[(data/*.csv)]
    E <--> D
```

See [architecture details](docs/ARCHITECTURE.md) for data flow and module boundaries.

## Run locally

```powershell
git clone https://github.com/roy-a11y/TravelOps-Lite.git
cd TravelOps-Lite
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The public deployment intentionally blocks writes. For local operator editing only:

```powershell
$env:TRAVELOPS_ALLOW_WRITES = "true"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Never set this variable in Streamlit Community Cloud.

## Evidence and limits

- `data/benchmark_results.csv` has **0** saved observations. This project makes no measured time-saving claim.
- The included synthetic classification set has 20 cases; the current keyword rules match 19 expected categories (95.0%). This is a small rule test, not AI-model or real-world performance evidence.
- Final local verification on Python 3.12.10: 46 Pytest tests passed; pip-audit found no known dependency vulnerabilities. See the [testing evidence](docs/TESTING.md).
- CSV storage, no authentication, date-only travel fields, and keyword matching make this a portfolio MVP, not a production travel system.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Configuration and deployment](docs/CONFIGURATION.md)
- [API reference](docs/API_REFERENCE.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [Testing evidence](docs/TESTING.md) and [testing guide](docs/TESTING_GUIDE.md)
- [Security policy](SECURITY.md) and [security/code-quality audit](docs/CODE_QUALITY_REPORT.md)
- [Deployment guide](docs/DEPLOYMENT.md), [contributing guidance](CONTRIBUTING.md), and [change log](CHANGELOG.md)

## License

Copyright (c) 2026 Shamba Roy. Released under the [MIT License](LICENSE).
