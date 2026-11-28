# Streamlit Community Cloud deployment

## Release status

The public repository and Streamlit Community Cloud deployment are live. The deployed endpoint is [travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app](https://travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app/). It returned HTTP 200 on 28 November 2026. This is availability evidence only; repeat the interactive checklist after a future deployment.

## Deployment settings

| Setting | Value |
| --- | --- |
| Repository | `roy-a11y/travelops-lite` |
| Branch | `main` |
| Main file | `app.py` |
| Python | `3.12` selected in Advanced settings |
| Deployed URL | `https://travelops-lite-r2hz9pcd5xoysyfmekxgbc.streamlit.app/` |
| Hosting | Streamlit Community Cloud free tier |

## Manual deployment steps

1. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/) with the GitHub account that owns the repository.
2. Select **Create app** and choose `roy-a11y/travelops-lite`, branch `main`, and `app.py`.
3. Open **Advanced settings** and select Python 3.12. Do not add `TRAVELOPS_ALLOW_WRITES` or any secret; no environment variables are required.
4. Choose `travelops-lite` only if the subdomain field confirms it is available, then click **Deploy**.
5. Wait for the build log to finish, then complete the post-deployment checks below.

## Public-demo safety

The app defaults to read-only mode when `TRAVELOPS_ALLOW_WRITES` is absent. Visitors can browse, filter, run rule-based classification, inspect risks, and download sanitized reports. They cannot persist bookings, tickets, benchmark measurements, or test-label edits to the shared CSV files.

Community Cloud currently controls parts of server configuration and may override local XSRF settings. The read-only design avoids anonymous data mutation, but Community Cloud is not appropriate for real customer data or production travel operations.

## Post-deployment checks

- Confirm dashboard charts and metrics load.
- Confirm booking and support save buttons are disabled.
- Confirm reports download as CSV and Excel.
- Confirm the Business Impact page shows read-only benchmark and label controls.
- Confirm the actual live URL loads in a private browser window.
