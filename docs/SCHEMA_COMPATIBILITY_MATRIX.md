# Schema compatibility matrix

Legend: **explicit** means declared directly by the Django model or migration;
**inferred** means required by application behavior; **proposed** means added
for the prototype reconstruction and requiring review.

| Table | Django model | Primary key | Foreign keys | Precision / nullability | Unique constraints | Indexes |
| --- | --- | --- | --- | --- | --- | --- |
| `customers` | `Customers` | `customer_id uuid` explicit | none | `email`, `phone`, `city` nullable; others required explicit | `customer_code`, nullable `email` explicit | PK/unique # BS-BE-003B — Schema Approval and Execution

## Approval

The proposed model-derived prototype ledger schema has been reviewed.

Approval is granted to apply the existing database/schema/001_ledger_schema.sql to the dedicated isolated local bank_sahayak PostgreSQL database, subject to the verification requirements below.

Proceed with Stages F through I of the previous BS-BE-003B assignment.

Do not redesign the approved schema unnecessarily.

## 1. Pre-Execution Verification

Before executing any DDL:

- Verify PostgreSQL is running.
- Verify the actual database name.
- Verify the authenticated database role.
- Verify the server address and port.
- Confirm that the database is the dedicated local synthetic development database.
- Confirm that no unrelated or existing banking data is present.
- Confirm that the proposed SQL file matches the reviewed five-table schema.
- Inspect Git status and preserve existing uncommitted changes.

Stop if the target database differs from the approved environment.

## 2. Additional Review Finding — Transfer Linkage

The current transactions schema does not contain an explicit transfer correlation ID or related transaction ID.

Inspect banking/services.py and relevant tests to establish how TRANSFER_OUT and TRANSFER_IN records are linked.

Report:

- The actual linkage mechanism.
- Whether reference numbers share a common identifier.
- Whether both records can be reliably associated with one transfer.
- Whether the linkage survives retries.
- Whether the current DDL supports the existing implementation.

Do not introduce new transaction columns or modify transfer logic during this task.

If an actual schema incompatibility is found, stop before executing the DDL and report the issue.

If the existing implementation is compatible but linkage is weak or absent, record it as a future integrity-hardening gap.

## 3. Apply the Approved Ledger Schema

Apply database/schema/001_ledger_schema.sql.

The schema must create only:

- customers
- accounts
- transactions
- loans
- service_requests

Preserve:

- Existing UUID primary keys.
- Existing field names and data types.
- Existing foreign-key relationships.
- Numeric precision.
- Unique constraints.
- Approved query indexes.
- Existing managed=False ownership.

Requirements:

- Use transactional execution.
- Stop on the first SQL error.
- Ensure a failed schema application does not leave a partially initialized ledger.
- Use one clearly defined transaction boundary; avoid conflicting nested transaction management between the SQL file and Python initialization tooling.
- Do not use DROP TABLE or TRUNCATE.
- Do not silently ignore existing incompatible tables.
- Do not insert synthetic records.

## 4. Verify Physical Database Schema

After successful initialization, verify:

- All five ledger tables exist.
- All expected columns exist.
- Column types match the Django models.
- Primary keys are correct.
- Foreign keys reference the correct columns.
- Required uniqueness constraints exist.
- Decimal precision and scale are correct.
- Nullability matches the model definitions.
- All four approved query indexes exist.

Use PostgreSQL system catalogs or information_schema where appropriate.

Produce actual verification results rather than relying only on successful SQL execution.

## 5. Apply Django Migrations

Once external ledger tables are verified:

1. Run python manage.py check --database default.
2. Run python manage.py showmigrations.
3. Run python manage.py migrate --plan.
4. Verify all external-table dependencies.
5. Apply Django migrations.
6. Run showmigrations again.
7. Run makemigrations --check --dry-run.

Verify that:

- Authentication tables exist.
- Token authentication tables exist.
- CustomerProfile exists.
- CustomerProfile references the correct external customers table.
- Idempotency-related tables exist if defined by current migrations.
- All required migrations are applied.

Do not use fake migrations.

Do not modify existing migration files merely to suppress initialization errors.

## 6. Verify ORM Compatibility

Using the existing project virtual environment, perform read-only ORM queries for every unmanaged ledger model.

Verify:

- Customers.
- Accounts.
- Transactions.
- Loans.
- ServiceRequests.

Use queries that actually select model columns, not only COUNT(*) or EXISTS, because those may fail to detect missing or incompatible columns.

Empty query results are expected.

Also verify that managed authentication and CustomerProfile models can be queried successfully.

Do not create customer records or authentication users during this task.

## 7. Reproducible Initialization Tooling

Complete the cross-platform database initialization and verification tooling.

Suggested files:

- database/scripts/initialize_schema.py
- database/scripts/verify_schema.py
- database/README.md

The initialization script must:

- Read the existing local DB_* configuration.
- Verify the target database.
- Reject non-local database targets by default.
- Apply the approved schema safely.
- Detect an already initialized schema.
- Verify compatibility before reporting an existing schema as valid.
- Fail clearly on partial or incompatible schema.
- Avoid exposing credentials.
- Avoid destructive operations.

Repeated execution against an already initialized compatible database must not damage existing tables or records.

The verification script must be read-only.

Document exact macOS and Windows execution commands.

## 8. Test Database Preparation Investigation

Inspect how the current Django test suite handles externally managed tables.

Determine:

- Whether Django's test runner creates a separate database.
- Whether external ledger tables are initialized in that test database.
- Whether CustomerProfile migrations would fail before external schema creation.
- Whether the current application role can create test databases.
- What isolated test database strategy is appropriate.

Do not grant broad database privileges to the runtime application role merely to make tests run.

Prepare a recommended test database initialization approach for BS-BE-004.

Do not run tests that could mutate the main development database.

## 9. Documentation Updates

Update:

- database/README.md
- docs/LEDGER_SCHEMA_DESIGN.md
- docs/SCHEMA_COMPATIBILITY_MATRIX.md
- docs/DATABASE_INITIALIZATION_PLAN.md
- docs/LEDGER_INITIALIZATION_REPORT.md

Document:

- Actual schema execution results.
- Migration execution results.
- Physical schema verification.
- ORM compatibility.
- Transfer linkage findings.
- Initialization commands.
- Test database requirements.
- Remaining security and integrity limitations.

## 10. Scope Restrictions

Do not implement:

- Synthetic seed data.
- Demo authentication users.
- Card management.
- Beneficiary management.
- New banking endpoints.
- Idempotency refactoring.
- Pagination.
- Loan or service-request enhancements.
- Agent orchestration.
- Voice processing.
- Frontend functionality.

Do not change existing banking business logic or unmanaged model ownership.

## 11. Acceptance Criteria

This task is complete when:

- All five approved external ledger tables exist.
- Physical schema compatibility checks pass.
- All required Django migrations are applied.
- CustomerProfile foreign-key dependencies are satisfied.
- All unmanaged models can be queried successfully.
- Initialization tooling is reproducible and non-destructive.
- The test database initialization requirements are documented.
- No synthetic banking records have been inserted.
- Existing banking business logic remains unchanged.

## 12. Final Report

Return:

1. Executive summary.
2. Pre-execution verification.
3. Transfer linkage findings.
4. Ledger schema execution results.
5. Physical schema verification.
6. Django migration results.
7. ORM compatibility results.
8. Initialization tooling.
9. Test database strategy.
10. Files created or modified.
11. Commands executed and actual outcomes.
12. Remaining blockers.
13. Recommended next task.

Finish with one status:

- LEDGER_SCHEMA_READY
- LEDGER_SCHEMA_PARTIALLY_READY
- LEDGER_SCHEMA_BLOCKED

Stop after completing this task.

Do not proceed to synthetic data seeding until the next implementation stage is approved.only explicit |
| `accounts` | `Accounts` | `account_id uuid` explicit | `customer_id → customers.customer_id` explicit | `balance numeric(14,2)`; all fields required explicit | `account_number` explicit | `customer_id` proposed |
| `transactions` | `Transactions` | `transaction_id uuid` explicit | `account_id → accounts.account_id` explicit | `amount numeric(14,2)`; `description` nullable explicit | `reference_number` explicit | `(account_id, occurred_at DESC)` proposed |
| `loans` | `Loans` | `loan_id uuid` explicit | `customer_id → customers.customer_id` explicit | principal/outstanding `numeric(14,2)`; rate `numeric(5,2)` | none declared | `(customer_id, created_at DESC)` proposed |
| `service_requests` | `ServiceRequests` | `request_id uuid` explicit | `customer_id → customers.customer_id` explicit | all fields required explicit | `ticket_number` explicit | `(customer_id, created_at DESC)` proposed |

## Application behavior cross-check

| Behavior | Source evidence | Schema treatment |
| --- | --- | --- |
| UUIDs are application-generated | `banking/services.py`, loan/service serializers | No identity/default generation |
| Transfer creates two linked rows | `banking/services.py` | No trigger; application writes both rows atomically |
| Transaction references are generated in Python | `banking/services.py` | Unique varchar only |
| Loan creation starts `PENDING` | `banking/loans/serializers.py` | No database default or CHECK |
| Service request creates `OPEN` ticket | `banking/service_requests/serializers.py` | No database default or CHECK |
| Active accounts only for money movement | `banking/services.py` | Application validation only |
| Money calculations use two decimals | account/transaction/loan models | Exact numeric precision |

## Unresolved original-schema assumptions

The original database's ownership, grants, physical indexes, FK actions,
defaults, collation, check constraints, and status domains remain unknown.
The proposed DDL must be compared with authoritative resources if they become
available.

## Verification outcome

The approved DDL was applied to the empty local database and verified through
`information_schema` and PostgreSQL catalogs. All 42 expected columns, primary
keys, foreign keys, unique constraints, numeric precision/scale values,
nullability, and four approved indexes matched the matrix. All five tables are
empty.
