# Idempotency test report

Date: 2026-12-04

## Automated results

- Isolated Django suite: 19/19 passed.
- Existing rollback-safe operation checks: 12/12 passed.
- Existing financial integrity probes: rollback and concurrent withdrawal passed.
- Migration consistency: no changes detected.
- Django database system check: passed.
- `git diff --check`: passed.

## Regression coverage

The new tests cover missing keys, first execution, exact replay, equivalent
decimal representations, changed amount, source/destination, operation,
description, invalid input, different-user scoping, legacy records,
authentication/ownership on replay, stored status/body, balances, ledger row
counts, and idempotency-record counts.

## PostgreSQL concurrency results

`database/scripts/verify_idempotency_integrity.py` passed all probes against
`bank_sahayak_test`:

- Concurrent duplicate withdrawal: one execution, two successful responses.
- Concurrent duplicate deposit: one execution, two successful responses.
- Concurrent same-source transfers with insufficient funds: one success and one
  rejection, with no partial pair.
- Opposing transfers: both completed without deadlock and conserved balances.
- Failure injected after financial execution: balances, ledger rows, and the
  idempotency record all rolled back.

The probes use separate PostgreSQL connections, synchronization primitives,
bounded joins, and explicit cleanup. No probe targets `bank_sahayak`.
