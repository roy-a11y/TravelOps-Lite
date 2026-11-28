# Architecture

## Runtime structure

```mermaid
flowchart TB
    Browser[Browser] --> Streamlit[app.py: Streamlit pages]
    Streamlit --> Utils[utils.py]
    Streamlit --> Evaluation[evaluation.py]
    Evaluation --> Utils
    Utils --> Bookings[(data/bookings.csv)]
    Utils --> Tickets[(data/tickets.csv)]
    Utils --> Benchmarks[(data/benchmark_results.csv)]
    Utils --> TestCases[(data/test_complaints.csv)]
    Seed[seed_data.py] --> Utils
    Seed --> Bookings
    Seed --> Tickets
```

## Module responsibilities

| Module | Actual responsibility | Dependencies |
| --- | --- | --- |
| `app.py` | Five Streamlit pages, form presentation, navigation, downloads, and safe UI error messages. | `utils.py`, `evaluation.py`, Streamlit, Pandas, Plotly |
| `utils.py` | CSV loading/writing, locking, validation, literal search, rule-based triage, SLA helpers, and safe exports. | Pandas; Python standard library |
| `evaluation.py` | KPI, risk, benchmark, classification-evaluation, and multi-sheet workbook calculations. | `utils.py`, Pandas, OpenPyXL through Pandas |
| `seed_data.py` | Reproducible fictional bookings and tickets; guarded initialization/reset. | `utils.py`, Pandas |
| `data/*.csv` | Local persistent demonstration data. | Read by `app.py` through `utils.load_csv` |

## Data flow and write protection

```mermaid
sequenceDiagram
    participant UI as Streamlit form
    participant U as utils.py
    participant CSV as CSV data file
    UI->>U: validate and request write
    U->>U: check TRAVELOPS_ALLOW_WRITES
    alt write mode enabled
        U->>CSV: acquire sidecar lock, read, validate, atomically replace
        CSV-->>U: updated data
        U-->>UI: success or DataError
    else public demo mode
        U-->>UI: DataError: read-only
    end
```

The public Streamlit deployment leaves `TRAVELOPS_ALLOW_WRITES` unset. This disables persistent booking, ticket, benchmark, and test-label changes. It is not authentication or multi-user authorization.

## Operational rules

- Unresolved tickets are overdue strictly after 24 hours from `created_at`.
- A travel date is date-only. A pending voucher whose travel date is today or tomorrow is conservatively flagged Critical.
- A resolved ticket receives `resolved_at` on its transition to Resolved; reopening clears it. A later resolution is measured from the original creation time.
- Complaint classification is fixed keyword matching, not an AI integration. It creates editable suggestions only and never sends messages or approves refunds.

See [API reference](API_REFERENCE.md), [data dictionary](DATA_DICTIONARY.md), and [configuration](CONFIGURATION.md).
