# Internal service authentication

The Django backend remains the authority for customer identity, ownership,
balances, ledger writes, and idempotency. Sensitive agent-controlled routes
also require a separate shared secret identifying the trusted FastAPI
orchestration service.

## Configuration

```dotenv
REQUIRE_INTERNAL_SERVICE_AUTH=true
BANK_SAHAYAK_SERVICE_KEY=<locally generated secret>
```

Generate the local value with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Store it only in the ignored local `.env`. The FastAPI adapter should load the
same value from its own protected local configuration; it must never send the
secret to the model, browser, logs, query string, or user-visible response.
When enforcement is enabled, a missing configured secret fails closed.

## Protected routes

The following routes require both `Authorization: Token <customer-token>` and
`X-BankSahayak-Service-Key: <secret>`:

- `POST /api/accounts/{account_number}/withdraw/`
- `POST /api/accounts/{account_number}/transfer/`
- `POST /api/cards/{card_id}/block/`
- `POST /api/loans/`
- `POST /api/service-requests/`
- `GET /api/beneficiaries/{beneficiary_id}/resolve/`

The service key does not grant customer access. Ownership checks, staff
permissions, idempotency, and throttling remain independent. Invalid or missing
service authentication returns HTTP 403 with code
`INTERNAL_SERVICE_AUTH_REQUIRED`; the response does not distinguish a missing,
wrong, or unconfigured secret.

Staff deposit remains protected by `IsAdminUser` and is not part of the
customer-facing agent tool set. Public registration and legacy Django AI remain
disabled by default.

The comparison uses constant-time secret comparison. This is a lightweight
local integration boundary, not OAuth, a gateway, or a production secret
manager.
