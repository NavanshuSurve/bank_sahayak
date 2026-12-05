# Idempotency design

## Previous implementation findings

The original wrapper required `Idempotency-Key`, scoped records by
authenticated user, detected operation-name reuse, and stored the original
HTTP status and JSON response. It created a record inside an outer
`transaction.atomic()` before invoking the financial handler. The handler's
nested service transaction and response persistence therefore committed or
rolled back with the record. A user-row `select_for_update()` serialized
concurrent requests for that user.

The missing control was request identity: a changed amount, destination, or
description with the same operation and key replayed the first response.

## Current design

`IdempotencyRecord.request_fingerprint` stores a nullable 64-character SHA-256
hex digest. It is nullable only to preserve old records non-destructively.
New records are created after serializer validation and before financial
execution. The fingerprint is generated server-side from validated effective
parameters.

The existing unique constraint on `(user, key)` remains unchanged. The
authenticated user row is locked before lookup/reservation, so two concurrent
requests for the same user cannot both reserve the key. The financial service
then locks affected account rows, and the response is stored before the outer
transaction commits.

The same lifecycle now covers the write-risk creation endpoints
`loan_create` and `service_request_create`. Their fingerprints use only
validated effective fields; server-owned customer identity, status, UUIDs,
timestamps, and generated service-request ticket numbers are never client
inputs. Loan creation replays the created `PENDING` request, while
service-request creation replays the created `OPEN` ticket.

## Legacy behavior

An old record with no fingerprint is not guessed or overwritten. Reuse returns
HTTP 409 with `IDEMPOTENCY_LEGACY_RECORD_UNVERIFIABLE`. This prevents an
unverifiable legacy key from authorizing a new financial mutation.

## Migration

Migration `banking.0003_idempotencyrecord_request_fingerprint` adds the nullable
field only to the Django-managed idempotency table. The five external ledger
tables and their schema are unchanged.
