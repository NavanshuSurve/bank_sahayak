# Implementation status

## Completed

- Reproducible Python environment and pinned dependencies.
- Local PostgreSQL ledger schema and managed migrations.
- Deterministic synthetic development data and demo authentication.
- Isolated test database provisioning and guarded Django test runner.
- Account-list defect fix and regression tests.
- Runtime baseline and financial integrity verification.
- Environment-backed secret/debug/host configuration.
- Registration-disabled and legacy-AI-disabled security boundaries.
- Local in-process authentication/banking throttles.
- Separate non-superuser test database role.
- Canonical idempotency fingerprints and conflict detection for money movement.
- Transactionally coupled idempotency reservation, ledger mutation, and replay.
- PostgreSQL concurrency and rollback probes for duplicate money movements.
- Canonical monetary-string serialization, validated filters, and bounded list pagination.
- Machine-readable error responses and health/readiness endpoints.
- Explicit banking OpenAPI serializers and operation IDs.
- Agent and frontend API handover documentation.
- Managed card and beneficiary services with additive synthetic fixtures.
- Idempotent card blocking and sensitive beneficiary resolution.
- Internal service authentication for sensitive orchestration routes.
- Final agent-facing capability manifest and consolidated local initialization.

## Current status

`BANKING_BACKEND_PROTOTYPE_READY_WITH_KNOWN_GAPS`

The backend is suitable for isolated prototype testing. It is not production
ready and retains the documented transfer-linkage, distributed-throttling,
legacy-record, prototype loan-policy, lightweight shared-secret, unverified
Windows execution, and deployment-hardening gaps.

## Next task

Begin the separate FastAPI orchestration implementation only after explicit
approval; keep the default agent tool policy read-only.
