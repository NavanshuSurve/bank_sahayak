# Security baseline test report

Date: 2026-12-04

Status: `BACKEND_SECURITY_READY_WITH_KNOWN_GAPS`

## Results

- Isolated Django tests: 11/11 passed.
- Existing rollback-safe operation checks: 12/12 passed.
- Atomic rollback and concurrent withdrawal probes: passed.
- Login, invalid credentials, token, missing/invalid token, ownership, and
  staff separation: passed.
- Registration-disabled no-side-effect test: passed.
- Disabled AI no-provider-invocation test: passed.
- Login and authenticated-banking HTTP 429 tests: passed.
- Development database preservation: passed.

## Configuration checks

- `manage.py check`: passed.
- `manage.py check --database default`: passed.
- `manage.py makemigrations --check --dry-run`: passed.
- `manage.py check --deploy`: intentionally reports development warnings and
  the console email backend error; these were not suppressed.

## Database preservation

The pre-task development baseline was 5 customers, 9 accounts, 60 transactions,
5 profiles, and 6 users. Post-task counts and sanitized account/transaction/
profile/user hashes matched the baseline. Existing tokens were not rotated.

## Remaining security gaps

- Public registration is disabled rather than backed by identity verification.
- Throttling is in-process and not distributed.
- Runtime role retains public-schema CREATE for local migrations.
- Idempotency request fingerprints are not implemented.
- Monetary response serialization is inconsistent.
- HTTPS, HSTS, secure cookies, production email, and centralized throttling
  remain deployment requirements.
