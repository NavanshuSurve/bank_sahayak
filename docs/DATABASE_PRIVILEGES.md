# Database privilege assessment

## Roles

### `bank_sahayak_app`

Normal development runtime role. Verified non-superuser with no `CREATEDB` or
`CREATEROLE`. It can read ledger data, insert/update permitted banking records,
and cannot delete ledger rows. It does not own the external ledger tables. It
retains public-schema CREATE because the current local migration workflow needs
it; this should be reduced after a production schema-ownership plan is approved.

### `bank_sahayak_test_app`

Separate non-superuser role for `bank_sahayak_test`. It has test-only fixture
privileges and no database/role creation privileges. It is not used by the
persistent development runtime.

### Local seed/schema administrator

The local PostgreSQL administrator applies schema DDL and inserts synthetic
customers. Those credentials are not embedded in source or application config.

## Responsibilities

| Operation | Required authority |
| --- | --- |
| Ledger schema initialization | Schema/database administrator |
| Django migrations | Runtime role currently needs local DDL privileges |
| Synthetic customer seeding | Separate local seed administrator |
| Normal runtime reads/writes | `bank_sahayak_app` |
| Automated tests | `bank_sahayak_test_app` on `bank_sahayak_test` |

No privilege was blindly revoked because doing so would break the current local
migration workflow. No runtime role was granted superuser, `CREATEDB`, or
`CREATEROLE`.
