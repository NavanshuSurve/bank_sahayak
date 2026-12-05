# Prototype ledger schema design

## Review status

This is the Stage E review artifact for BS-BE-003B. The approved DDL has now
been executed against the isolated local database. It is a model-derived
prototype reconstruction because no authoritative external DDL or dump was
found.

## Dependency order

```text
customers
  ├── accounts
  │     └── transactions
  ├── loans
  └── service_requests
```

The SQL file creates tables in this order. Django-managed `CustomerProfile`
comes later through `banking.0001_initial` and references `customers`.

## Explicit model-derived definitions

- Table and column names match the unmanaged Django models.
- UUID primary keys are supplied by application code; no database defaults or
  sequences are introduced.
- `DateTimeField` columns use `timestamptz`, matching PostgreSQL's normal Django
  mapping with `USE_TZ = True`.
- Decimal fields use the exact model precision and scale.
- Nullable fields match `null=True` exactly.
- Declared unique fields are represented as unique constraints.
- Foreign keys use PostgreSQL's default `NO ACTION` behavior, consistent with
  the model's `DO_NOTHING` behavior rather than inventing cascade rules.

## Proposed operational indexes

The models do not declare indexes, but the application filters by customer,
account, and time ordering. The DDL proposes:

- `accounts(customer_id)`
- `transactions(account_id, occurred_at DESC)`
- `loans(customer_id, created_at DESC)`
- `service_requests(customer_id, created_at DESC)`

Primary-key and unique constraints provide the remaining required lookup
indexes.

## Deliberately omitted rules

No CHECK constraints, triggers, stored procedures, generated values, or status
domains are added. The code uses `ACTIVE`, `SUCCESS`, `PENDING`, `OPEN`,
`DEPOSIT`, `WITHDRAWAL`, `TRANSFER_OUT`, and `TRANSFER_IN`, but the models do
not declare choices and the original database behavior is unknown.

No nonnegative-balance constraint is added because the original domain's
overdraft policy is unknown. Application services currently reject insufficient
withdrawals/transfers.

## Execution outcome

The five tables and four approved indexes were created successfully. The
application role received SELECT on `customers`, SELECT/INSERT/UPDATE on the
other four ledger tables, and REFERENCES where required for Django's managed
foreign key. No DELETE privilege was granted. No records were inserted.

## Migration plan

1. Review and approve `database/schema/001_ledger_schema.sql`.
2. Apply it as the local schema owner to the dedicated empty database.
3. Verify table definitions, foreign keys, unique constraints, indexes, and
   numeric precision.
4. Run `python manage.py check --database default`.
5. Run `python manage.py migrate` to create only Django-managed tables.
6. Verify `CustomerProfile.customer_id` references `customers.customer_id`.
7. Run read-only ORM queries against all five unmanaged models.

No synthetic data or money movement is part of this review checkpoint.
