# Backend architecture

The Django REST backend is the authoritative local banking service. The future
FastAPI application is an orchestration client and is not implemented here.

```text
Customer token + service key
          |
          v
DRF routes -> serializers/ownership -> banking services -> PostgreSQL
                                  |                    |
                                  +-- idempotency -----+
```

The five ledger tables (`customers`, `accounts`, `transactions`, `loans`, and
`service_requests`) remain externally owned Django `managed=False` tables.
Django migrations own authentication, `CustomerProfile`, idempotency, cards,
and beneficiaries. Financial services use PostgreSQL transactions and row
locks. Sensitive integration writes add the internal service-authentication
check before business mutation; customer authentication and ownership remain
mandatory.

The default customer-facing agent boundary is read-only. Transfer, card block,
loan creation, and service-request creation are documented tool mappings but
remain disabled until deterministic confirmation is implemented in the future
FastAPI layer.
