# Authentication and authorization security

## Existing controls

- DRF token authentication is supported alongside session authentication.
- Protected banking endpoints require `IsAuthenticated`.
- Customer identity is resolved from `CustomerProfile`, never from request-body
  customer IDs or agent-supplied identity.
- Account and transaction queries are customer-scoped.
- Staff-only deposits require `IsAdminUser`.
- Customer users are created without staff/superuser flags.
- Passwords are hashed through Django's `create_user` path.
- Tokens are issued through DRF's token model.
- CustomerProfile has one-to-one user/customer relationships.

## Registration contract

Public registration is disabled by default and returns HTTP 403:

```json
{"detail":"Public registration is disabled for this environment."}
```

No user, profile, or token is created. This is appropriate for the local
prototype because trusted seed tooling provisions demo customers.

If explicitly enabled, the existing serializer requires `username`, a password
of at least 12 characters, and an existing `customer_code`; duplicate profiles
and usernames are rejected. Staff fields are not serializer inputs. A future
real onboarding flow still needs identity verification before enabling public
registration.

## Verified behavior

- Valid login: 200.
- Invalid credentials: 401.
- Missing/invalid token: 403 under the current session-before-token ordering.
- Cross-customer account/transaction access: 404.
- Customer deposit attempt: 403.
- Customer identity cannot be overridden through URL/body parameters.

Authentication ordering and HTTP status contracts were preserved.
