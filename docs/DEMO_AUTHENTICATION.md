# Demo authentication

The backend uses Django users, `CustomerProfile`, and DRF token authentication.
Customer usernames are their synthetic customer codes: `CUST001` through
`CUST005`. Each is mapped to exactly one matching customer and has neither
staff nor superuser privileges.

`BANK_ADMIN` is a separate staff-only user for deposit authorization. It is not
linked to a customer profile and must not be used by customer-facing workflows.

## Credential handling

The seed command generates passwords with Python's `secrets` module and stores
them locally in the ignored file:

```text
database/.demo_credentials.json
```

The file is created with owner-only permissions. It must never be committed,
copied into reports, sent to an AI provider, or used outside the local demo
environment. Re-running the seed does not reset passwords or tokens.

To obtain a token for a local smoke test, log in through the existing endpoint:

```bash
curl -X POST http://127.0.0.1:8000/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"CUST001","password":"<read locally>"}'
```

The login response contains the DRF token. Do not place that token in source
control or documentation.
