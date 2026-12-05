# Card and beneficiary test report

Date: 2026-12-04

## Automated results

- Complete isolated Django suite: 33/33 passed.
- Existing banking operation checks: 12/12 passed.
- Existing financial integrity probes: passed.
- Existing idempotency probes: passed.
- Card/beneficiary functional and security tests: 9/9 passed.
- Django system checks: passed.
- Migration consistency: no changes detected.
- OpenAPI generation/validation: passed with zero warnings and zero errors.
- `git diff --check`: passed.

## Feature coverage

Card tests cover masking, owned listing behavior, invalid identifiers,
authentication, cross-customer privacy, reason validation, missing keys,
exact replay, conflicting keys, terminal already-blocked behavior, rollback,
metadata preservation, no balance changes, no ledger writes, and model
validation.

Beneficiary tests cover owner filtering, case-insensitive and nickname search,
duplicate-name ambiguity, masked responses, inactive beneficiaries, inactive
destinations, trusted exact resolution, no-store headers, cross-customer
resolution rejection, invalid query parameters, and no financial mutation.

## PostgreSQL concurrency probes

`database/scripts/verify_card_beneficiary_integrity.py` passed:

- Concurrent duplicate card blocking: one side effect and two successful replay
  responses.
- Concurrent different-key card blocking: one successful block and one
  `CARD_ALREADY_BLOCKED` conflict.
- Injected failure after card update: card and idempotency state rolled back;
  retry succeeded exactly once.

All probes use `bank_sahayak_test` and separate database connections. The
development database was not used for mutation probes.

## Synthetic data

The additive seed created 8 cards and 10 beneficiaries on first execution and
created 0 cards/beneficiaries on the immediate repeat. Existing financial
verification remained at 5 customers, 9 accounts, 60 transactions, 5 loans,
5 service requests, 5 profiles, 6 users, and 6 tokens.
