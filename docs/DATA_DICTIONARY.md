# Data dictionary

All tracked records are synthetic. `utils.load_csv` reads CSV cells as text, validates the schema, then converts booking amounts and benchmark numeric fields for application use.

## Current tracked datasets

| File | Rows | Purpose |
| --- | ---: | --- |
| `data/bookings.csv` | 51 | Booking-operation records. |
| `data/tickets.csv` | 16 | Customer complaint and escalation records. |
| `data/benchmark_results.csv` | 0 | Operator-entered benchmark observations. |
| `data/test_complaints.csv` | 20 | Synthetic rule-evaluation cases. |

## `bookings.csv`

| Column | Stored form | Valid values / rule | Meaning |
| --- | --- | --- | --- |
| `booking_id` | text | Required, unique; 1-64 letters, digits, `_`, `-` | Booking identifier. |
| `customer_name`, `travel_agent`, `supplier_name`, `destination` | text | Required | Synthetic parties and destination. |
| `service_type` | text | `Hotel`, `Flight`, `Holiday Package` | Service category. |
| `booking_date`, `travel_date` | ISO date text | Valid dates; travel date cannot precede booking date | Date-only operational dates. |
| `booking_amount` | positive numeric | Finite and greater than zero | INR booking amount. |
| `booking_status` | text | `Confirmed`, `Pending`, `Escalated` | Booking workflow state. |
| `payment_status` | text | `Paid`, `Pending` | Payment state. |
| `voucher_status` | text | `Issued`, `Pending` | Voucher state. |
| `supplier_confirmation` | text | `Confirmed`, `Awaiting` | Supplier-confirmation state. |
| `remarks` | text | Optional; form fields are limited to 5,000 characters | Operator note. |

## `tickets.csv`

| Column | Stored form | Valid values / rule | Meaning |
| --- | --- | --- | --- |
| `ticket_id` | text | Required and unique | Ticket identifier. |
| `booking_id` | text | Required; selected from an existing booking by the creation UI | Associated booking. |
| `customer_name`, `complaint_text` | text | Required | Synthetic customer and issue description. |
| `complaint_category` | text | `Booking Failure`, `Refund Request`, `Payment Issue`, `Voucher Delay`, `Supplier Delay`, `General Inquiry` | Operator-reviewed category. |
| `priority` | text | `Low`, `Medium`, `High` | Operator-reviewed priority. |
| `suggested_action`, `suggested_response` | text | Required for ticket review | Editable rule suggestion and unsent response draft. |
| `ticket_status` | text | `Open`, `In Progress`, `Escalated`, `Resolved` | Ticket workflow state. |
| `created_at`, `updated_at`, `resolved_at` | ISO-like timestamp text | `resolved_at` may be blank | Operational timestamps. Resolution is cleared on reopening. |

`resolved_at` was added through a backward-compatible migration. It stays blank for historic rows without reliable resolution evidence, which excludes those rows from resolution-time KPIs.

## `benchmark_results.csv`

Each row contains `recorded_at`, `task_name`, three manual timings, three software-assisted timings, averages, `time_saved_minutes`, and `time_reduction_percent`. Trial and average values must be finite and positive. Calculated savings and reduction can be negative. The tracked file has no rows, so no measured business-impact result exists.

## `test_complaints.csv`

| Column | Meaning |
| --- | --- |
| `complaint_id` | Unique synthetic test-case ID. |
| `complaint_text` | Synthetic travel-related complaint. |
| `expected_category` | Human-reviewable expected category. |
| `expected_priority` | Human-reviewable expected priority. |

Exports sanitize formula-like text in copies only; stored CSV values are unchanged. See [API reference](API_REFERENCE.md#utils) and [security policy](../SECURITY.md).
