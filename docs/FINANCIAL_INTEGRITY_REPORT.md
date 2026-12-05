# Financial integrity report

## Scope

BS-BE-006 hardened deposit, withdrawal, and transfer idempotency without
adding endpoints, external infrastructure, transfer-correlation columns, or
constraints to the unmanaged ledger tables.

## Transaction boundary

Each mutation validates its serializer before reserving a key. The idempotency
reservation, service call, account row locks, balance updates, ledger inserts,
response serialization, and idempotency response update run in one PostgreSQL
transaction. A raised business or injected exception rolls back all of them.

Transfers lock both accounts in deterministic UUID order, then debit/credit
and insert the `-OUT`/`-IN` pair atomically. This preserves the existing
reference convention and avoids opposing-transfer deadlocks.

## Constraint review

| Candidate rule | Assessment |
| --- | --- |
| Positive transaction amount | Supported by serializer/service validation; future database rule needs external schema approval. |
| Nonnegative account balance | Application rule for withdrawals/transfers; no CHECK added because overdraft policy is unknown. |
| Account and transaction status values | Application behavior recognizes current values; domain approval is required before database domains/CHECKs. |
| Supported transaction types | Existing service constants are verified; no external-table constraint added. |
| Currency code validation | Compatibility and transfer equality are enforced in application code; no new ledger constraint added. |
| Positive loan principal/tenure | Existing serializer rules cover the prototype; outside BS-BE-006 money movement scope. |

## Linkage assessment

Transfer pairs still use one generated base reference with `-OUT` and `-IN`
suffixes. The convention is verified and unchanged. An explicit correlation
column remains a future schema decision and was intentionally not introduced.
