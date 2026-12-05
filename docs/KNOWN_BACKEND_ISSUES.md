# Known backend issues after baseline verification

## P2 — Transfer linkage is convention-based

Transfer pairs share a base reference with `-OUT` and `-IN` suffixes, but the
database has no explicit correlation column.

## P2 — Legacy idempotency records are unverifiable

Records created before request fingerprints were introduced retain their
operation and response but not their original parameters. Reuse fails closed
with `IDEMPOTENCY_LEGACY_RECORD_UNVERIFIABLE`; records are not silently
migrated or deleted.

## P2 — Loan request fields remain prototype-controlled

The loan request endpoint accepts a caller-supplied interest rate and does not
perform eligibility or approval decisions. The status is always `PENDING`.
This is documented for the future agent and is not a production loan policy.

## P2 — Beneficiary resolution remains a lightweight shared-secret boundary

`GET /api/beneficiaries/{beneficiary_id}/resolve/` is now protected by both the
customer token and `X-BankSahayak-Service-Key` when integration enforcement is
enabled. This is a local shared-secret boundary, not a production service
identity system. The future FastAPI adapter must retain both credentials
server-side and avoid exposing this route or full destination account numbers
to browsers/models.

## P2 — No distributed throttling

API throttling is local in-process throttling. A multi-process or distributed
deployment would need a shared cache and deployment-specific coordination.

## Resolved for disabled legacy AI — LiteLLM import-time retrieval

The legacy orchestrator is now lazy-loaded. With `ENABLE_LEGACY_AI=false`,
Django startup does not import LiteLLM or attempt remote model-cost retrieval.
Controlled offline verification initialized Django and served an authenticated
read while rejecting all non-localhost sockets. LiteLLM remains a dependency
and the legacy AI source remains available only when explicitly enabled.

## P1 — Deployment hardening remains environment-specific

`check --deploy` still reports expected localhost-development issues: debug
mode when explicitly enabled locally, console email backend, HTTPS redirect,
secure cookies, and HSTS. These are documented deployment requirements and were
not forced onto the HTTP localhost workflow.
