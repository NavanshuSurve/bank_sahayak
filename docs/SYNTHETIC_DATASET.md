# Synthetic demo dataset

The local `bank_sahayak` database contains a deterministic fictional dataset.
It uses reserved `.test` contact domains and does not represent real customers.

## Fixture contents

- 5 customers: `CUST001` through `CUST005`.
- 9 accounts: `SB100001` through `SB100009`.
- 60 transactions.
- 5 loans, all with `PENDING` status.
- 5 service requests, all with `OPEN` status.
- 5 customer profiles and 6 authentication users including `BANK_ADMIN`.
- 8 synthetic cards and 10 synthetic beneficiaries in Django-managed tables.

The account scenarios include multiple accounts for one customer, a valid
recipient, a low-balance account, an inactive account, a zero-balance account,
and a USD account for currency-mismatch demonstrations.

Feature fixtures include an active and terminally blocked card, repeated card
last-four values, a customer without cards, duplicate beneficiary names,
nickname matches, an inactive beneficiary, and an active beneficiary pointing
to the inactive `SB100007` account. Card/beneficiary fixture identifiers are
stable UUID5 values and the additive seed preserves demonstration state.

## Financial convention

The ledger stores transaction amounts as positive `numeric(14,2)` values. The
transaction type determines the sign:

- `DEPOSIT` and `TRANSFER_IN` add to the balance.
- `WITHDRAWAL` and `TRANSFER_OUT` subtract from the balance.

Each account's stored balance equals its documented opening balance plus the
signed sum of its seeded history. Opening balances are fixture metadata and are
not inserted as separate ledger rows.

Historical transfers use the existing convention:

- `TRF-DEMO-001-OUT` / `TRF-DEMO-001-IN`
- `TRF-DEMO-002-OUT` / `TRF-DEMO-002-IN`
- `TRF-DEMO-003-OUT` / `TRF-DEMO-003-IN`

The reference date defaults to `2026-12-04T12:00:00+00:00` and can be changed
with `DEMO_REFERENCE_DATE` before a fresh seed. Seed identifiers themselves are
stable UUID5 values derived from a private synthetic namespace.

## Commands

Use an authorized local seed role, not the runtime application role:

```bash
SEED_DB_USER="$(id -un)" \
  .venv/bin/python database/scripts/seed_demo_data.py --dry-run
SEED_DB_USER="$(id -un)" \
  .venv/bin/python database/scripts/seed_demo_data.py
SEED_DB_USER="$(id -un)" \
  .venv/bin/python database/scripts/verify_demo_data.py
SEED_DB_USER="$(id -un)" \
  .venv/bin/python database/scripts/seed_card_beneficiary_data.py
SEED_DB_USER="$(id -un)" \
  .venv/bin/python database/scripts/verify_card_beneficiary_data.py
```

Windows PowerShell uses the same scripts with `.venv\\Scripts\\python.exe` and
an explicitly configured `SEED_DB_USER`.

The initializer is transactional and local-only. It rejects conflicting or
partial records, does not delete or reset data, does not overwrite balances or
passwords on repeat execution, and stores generated credentials only in the
ignored `database/.demo_credentials.json` file.
