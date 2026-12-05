# Customer service request contracts

## `POST /api/service-requests/`

Authenticated customer only. Requires `Idempotency-Key` and accepts:

```json
{"category":"ACCOUNT","description":"Please provide a statement","priority":"LOW"}
```

Category is required and limited to 40 characters, description is required,
non-blank and limited to 2000 characters, and priority is required and limited
to 10 characters. Existing category and priority values are preserved without
inventing a new domain enum. Customer, UUID, ticket number, status, and
timestamps are server-controlled. Unknown fields are rejected. New requests
start `OPEN` and return HTTP 201.

The fingerprint includes category, description, and priority. Exact retries
return the same ticket; changed parameters return `409 IDEMPOTENCY_CONFLICT`.
Ticket generation keeps the existing `SRV-` format.

## Retrieval

- `GET /api/customers/{customer_code}/service-requests/` returns the owned
  paginated list.
- `GET /api/service-requests/{ticket_number}/` returns one owned ticket or
  privacy-preserving 404.

No editing, cancellation, escalation, staff workflow, or automatic complaint
resolution is implemented.
