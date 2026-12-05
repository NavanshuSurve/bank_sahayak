# Runtime baseline test report

Date: 2026-12-04

Status: `BASELINE_VERIFIED_WITH_KNOWN_GAPS`

## Summary

The isolated PostgreSQL test runner works, the account-list defect is fixed, the
complete discovered Django suite passes, and the existing rollback-safe banking
operation suite passes. Financial rollback and PostgreSQL row-locking behavior
were exercised against `bank_sahayak_test`.

## Test environment

- Test database: `bank_sahayak_test`
- Development database: `bank_sahayak`
- Settings: `config.test_settings`
- Runner: `config.test_runner.IsolatedDatabaseTestRunner`
- Runtime role retains no `CREATEDB` or superuser privilege.

Safe commands:

```bash
DJANGO_SETTINGS_MODULE=config.test_settings TEST_DB_NAME=bank_sahayak_test \
  .venv/bin/python manage.py test --verbosity=1
DB_NAME=bank_sahayak_test .venv/bin/python manage.py verify_operations
TEST_DB_ADMIN_USER="$(id -un)" \
  .venv/bin/python database/scripts/verify_financial_integrity.py
```

## Results

- Discovered Django tests: 7
- Passed: 7
- Failed/errors/skipped: 0
- Existing operation tests: 12/12 passed
- Atomic rollback probe: passed
- Concurrent withdrawal probe: passed; one success and one insufficient-funds rejection

## Account-list and ownership

The nested DRF `Request` defect was fixed with an undecorated shared helper.
Regression coverage includes one/multiple accounts, no accounts,
authentication, invalid token, cross-customer isolation, and both list routes.

Valid customer login returned HTTP 200. Missing authentication and invalid token
returned HTTP 403 under the current authentication ordering. Cross-customer
account and transaction access returned HTTP 404. Customer deposit was rejected
with HTTP 403.

## Financial baseline

Existing operation tests passed for deposits, withdrawals, transfers, amount
validation, insufficient funds, inactive/ownership behavior, currency mismatch,
loan creation, service-request creation, and idempotency replay.

Failure injection after the first transfer ledger insert rolled back both
balances and all transfer rows. Two synchronized withdrawals produced exactly
one success and one insufficient-funds rejection.

The same-operation/different-parameters idempotency limitation was reproduced:
the second request replays the original response. No refactor was made.

## Development preservation

The development dataset remained at 5 customers, 9 accounts, 60 transactions,
5 loans, 5 service requests, 5 profiles, 6 users, and 6 tokens. The seeded
balances and transaction records were unchanged after test-database operations.

See [KNOWN_BACKEND_ISSUES.md](KNOWN_BACKEND_ISSUES.md) for remaining gaps.
