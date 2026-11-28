# Security Policy

TravelOps Lite is a synthetic-data portfolio prototype. Do not submit real customer data, credentials, access tokens, or confidential travel records.

## Reporting a concern

If you find a security concern, do not post sensitive details in a public issue. Contact the repository owner through a private GitHub contact method after the repository is published. Include a minimal reproduction, the affected file or feature, and the potential impact.

## Public demo mode

The deployed Community Cloud application runs in read-only public demo mode. Persistent CSV edits, benchmark recording, and reviewed-label changes are disabled unless an operator explicitly sets `TRAVELOPS_ALLOW_WRITES=true` in a controlled local environment.

This project is not designed to store real personal data or operate as a production travel system.

## Latest local verification

On 28 November 2026, `pip-audit` found no known dependency vulnerabilities and `pip check` found no broken requirements in the project Python 3.12 environment. Bandit reported two low-severity B311 findings in `seed_data.py`: it uses fixed-seed `random.Random` for reproducible synthetic records. This is not used for credentials, tokens, security decisions, or production randomness; the findings remain visible and are not suppressed.

These checks are point-in-time signals, not a guarantee of absolute security. CSV storage, no authentication, and shared-hosting constraints remain documented limitations.
