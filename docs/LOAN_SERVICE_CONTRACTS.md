# Loan service contracts

## `POST /api/loans/`

Authenticated customer only. Requires `Idempotency-Key` and accepts:

```json
{"loan_type":"PERSONAL","principal_amount":"50000.00","annual_interest_rate":"12.50","tenure_months":24,"outstanding_amount":"50000.00"}
```

`outstanding_amount` is optional and defaults to `principal_amount`.
`loan_status`, customer, UUID, and timestamps are server-controlled. Principal
must be positive, interest rate non-negative, and tenure at least one month.
Unknown fields are rejected. The created loan is always `PENDING` and returns
HTTP 201.

The fingerprint includes every effective accepted field and excludes generated
UUID/timestamps. Exact retries replay the original loan; changed parameters
return `409 IDEMPOTENCY_CONFLICT`. The operation is write-risk and requires
separate future-agent confirmation. This prototype accepts a caller-supplied
interest rate and does not calculate eligibility or approve loans.

## Retrieval

- `GET /api/customers/{customer_code}/loans/` returns the owned paginated list.
- `GET /api/loans/{loan_id}/` returns one owned loan or privacy-preserving 404.

Monetary values are decimal strings. No approval, disbursement, repayment, or
eligibility workflow is implemented.
