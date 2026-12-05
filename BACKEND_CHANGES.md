# Bank Sahayak backend changes

This document summarizes the changes made to the original Django banking
backend before the `v0.1.0-prototype` release candidate.

## Runtime and environment

- Added a pinned Python 3.12 dependency manifest and reproducible virtual
  environment instructions.
- Moved Django secrets, database settings, security flags, throttles, and AI
  configuration to environment variables.
- Added a safe `.env.example` without credentials.
- Added macOS ARM64 and Windows x64 setup documentation.
- Added non-destructive local PostgreSQL initialization and verification
  scripts for development and isolated test databases.
- Added deterministic synthetic customers, accounts, transactions, loans,
  service requests, cards, beneficiaries, users, and tokens.

## Authentication and security

- Disabled public registration and the legacy Django AI endpoint by default.
- Added machine-readable authentication, authorization, validation, and
  service-unavailable errors.
- Added configurable login, banking, mutation, registration, and AI throttles.
- Added `CustomerProfile` identity resolution and customer-owned resource
  checks.
- Added internal orchestration authentication through
  `X-BankSahayak-Service-Key` for sensitive integration routes.
- Preserved staff-only deposit authorization.
- Lazy-loaded the legacy AI orchestration path so disabled startup remains
  offline and does not initialize LiteLLM.

## Financial integrity and idempotency

- Hardened deposit, withdrawal, and transfer validation and atomic execution.
- Added deterministic request fingerprints to the shared idempotency system.
- Added conflict detection for changed parameters and fail-closed handling for
  unverifiable legacy records.
- Added PostgreSQL concurrency and rollback verification for financial writes,
  card blocking, loan creation, and service-request creation.
- Standardized monetary responses as decimal strings.

## API additions and standardization

- Added customer identity, account detail, balance, transaction detail, loan
  detail, and service-request detail contracts.
- Added bounded pagination and validated filtering for historical lists.
- Added public `/health/` and `/ready/` operational endpoints.
- Added masked card listing/detail and idempotent card blocking.
- Added masked beneficiary listing/detail, deterministic search, and protected
  exact beneficiary resolution.
- Hardened loan and service-request creation with validation, ownership,
  generated identifiers, server-controlled statuses, and idempotency.
- Added OpenAPI schemas, stable operation IDs, Swagger UI, ReDoc, and frontend
  handover documentation.

## Verification status

- Isolated Django suite passes 48 of 48 tests.
- Banking operation checks pass 12 of 12 tests.
- Financial, idempotency, card/beneficiary, and extended-service integrity
  probes pass.
- OpenAPI validation, Django checks, migration consistency, dependency checks,
  schema verification, synthetic dataset verification, and `git diff --check`
  pass.
- The persistent development dataset remains at 5 customers, 9 accounts, 60
  transactions, 5 loans, 5 service requests, 8 cards, and 10 beneficiaries.

## Integration references

- Main setup and usage guide: [README.md](README.md)
- Release report: [docs/BACKEND_RELEASE_REPORT.md](docs/BACKEND_RELEASE_REPORT.md)
- API contracts: [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md)
- API changelog: [docs/API_CHANGELOG.md](docs/API_CHANGELOG.md)
- Swagger UI guide: [docs/SWAGGER_UI_GUIDE.md](docs/SWAGGER_UI_GUIDE.md)
- Agent capability manifest: [docs/integration/banking_tools.json](docs/integration/banking_tools.json)

## Known prototype limitations

- Windows setup instructions are prepared but have not been executed on the
  target laptop.
- Loan interest rates remain caller supplied and no eligibility, approval, or
  repayment policy is implemented.
- Transfer correlation remains reference-number based.
- Throttling is process-local.
- Internal service authentication uses a local shared secret.
- HTTPS, secure cookies, HSTS, production email, and distributed deployment
  configuration remain environment-specific work.
