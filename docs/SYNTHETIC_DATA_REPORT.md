# Synthetic data and test environment report

Date: 2026-12-04

Status: `SYNTHETIC_DATA_PARTIALLY_READY`

## Summary

The isolated development database now contains the deterministic synthetic
dataset and separate demo authentication accounts. The repeatable seed and
verification tools pass, and an isolated `bank_sahayak_test` database has been
created, schema-loaded, migrated, and verified empty.

One existing API defect was found during read-only smoke testing:
`GET /api/accounts/me/` returns HTTP 500 because `accounts_me` calls the already
DRF-decorated `account_list` function, causing a nested DRF `Request` assertion.
The task forbids changing banking logic, so the defect is preserved for
BS-BE-004.

## Preflight and row counts

Before seeding, the development ledger, auth, profiles, and tokens were empty;
the approved schema and migrations were present. After seeding:

| Dataset | Count |
| --- | ---: |
| Customers | 5 |
| Accounts | 9 |
| Transactions | 60 |
| Loans | 5 |
| Service requests | 5 |
| Customer profiles | 5 |
| Users | 6 |
| Tokens | 6 |

No records were inserted into the test database.

## Reconciliation

The verification tool passed for every account balance, all 60 transactions,
and all three transfer pairs. Transfer amounts and currencies match, and
`-OUT`/`-IN` references share the existing transfer base identifier convention.
No financial mutation endpoint was called against the development database.

## Repeatability

The first seed inserted 5 customers, 9 accounts, 60 transactions, 5 loans, 5
service requests, and 6 users. A second run inserted zero records and did not
overwrite passwords, tokens, or balances.

Generated credentials are stored only in the ignored local
`database/.demo_credentials.json` file.

## Test database

`bank_sahayak_test` was created using a separately authorized local role. The
approved five-table ledger schema and all Django migrations were applied. ORM
queries against the test database returned zero rows, confirming isolation from
development data. The runtime role was not granted `CREATEDB` or superuser
privileges.

## API smoke tests

The Django server was started on `127.0.0.1:8000`. Results:

| Request | Result |
| --- | --- |
| Login as `CUST001` | HTTP 200 |
| `GET /api/accounts/me/` | HTTP 500; existing nested-DRF-Request defect |
| `GET /api/accounts/SB100001/` | HTTP 200; balance `5220.00` |
| `GET /api/accounts/SB100001/balance/` | HTTP 200; balance `5220.0` |
| `GET /api/customers/CUST001/transactions/` | HTTP 200 |
| Filtered transaction list | HTTP 200 |
| Own transaction detail | HTTP 200 |
| Unauthenticated account list | HTTP 403 |
| Other customer's account | HTTP 404 |
| Other customer's transaction | HTTP 404 |

The failing endpoint was not modified.

## Files added or updated

- `database/seeds/demo_data.json`
- `database/scripts/seed_demo_data.py`
- `database/scripts/verify_demo_data.py`
- `database/scripts/prepare_test_database.py`
- `database/README.md`
- `docs/SYNTHETIC_DATASET.md`
- `docs/DEMO_AUTHENTICATION.md`
- `docs/TEST_DATABASE_SETUP.md`
- `docs/SYNTHETIC_DATA_REPORT.md`

## Security observations

- Seed insertion used a separate authorized local identity.
- The runtime application role was not elevated.
- Credentials and tokens are not included in source or reports.
- No real customer information was used.
- No destructive database commands were executed.
- No staff credential was used for customer smoke tests.

## Remaining blockers

1. Fix or separately approve the existing `/api/accounts/me/` defect in
   BS-BE-004.
2. Design the full test runner integration around an isolated preloaded ledger
   schema.
3. Keep synthetic seed reset as a separately approved future operation; no
   automatic destructive reset exists.

## Recommended next task

BS-BE-004 should address the failing account-list endpoint, add baseline API and
authentication tests using `bank_sahayak_test`, and verify money movement only
inside an isolated rollback-safe test environment.
