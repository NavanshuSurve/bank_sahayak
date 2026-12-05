# Loan and service request hardening test report

Date: 2026-12-04

## Results

- Complete isolated Django suite: 39/39 passed.
- Existing banking operation checks: 12/12 passed.
- Financial integrity probes: passed.
- Existing idempotency probes: passed.
- Card/beneficiary probes: passed.
- Extended service functional tests: 6/6 passed.
- Extended PostgreSQL concurrency/rollback probes: passed.
- OpenAPI generation/validation: zero warnings and zero errors.
- Django checks, migration checks, and `git diff --check`: passed.

## Concurrency coverage

`database/scripts/verify_extended_services_integrity.py` passed concurrent
identical/conflicting loan submissions, concurrent identical/conflicting
service requests, concurrent different-key service requests with unique
tickets, and failure-after-create rollback followed by successful retry for
both models. All probes use separate PostgreSQL connections and the isolated
test database.
