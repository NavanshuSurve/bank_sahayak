# Account-list defect fix

## Root cause

`accounts_me` called `account_list` directly. Both functions were decorated
with DRF's `@api_view`, so the first decorator converted Django's
`HttpRequest` into a DRF `Request`; the second decorator then asserted that its
argument was an `HttpRequest` and returned HTTP 500.

Observed exception:

```text
AssertionError: The `request` argument must be an instance of
`django.http.HttpRequest`, not `rest_framework.request.Request`.
```

## Fix

Added the undecorated `_account_list_response(request)` helper. Both decorated
endpoints now invoke that helper independently:

- `GET /api/accounts/`
- `GET /api/accounts/me/`

The helper still derives the customer from the authenticated user, filters
through `get_customer_accounts`, and serializes with the existing
`AccountSerializer`. No permissions, response fields, or account-query rules
were changed.

## Verification

- Authenticated customer with two accounts: passed, HTTP 200.
- Customer with no accounts: passed, HTTP 200 with `[]`.
- Unauthenticated request: rejected, HTTP 403.
- Invalid token: rejected, HTTP 403 under current authentication class ordering.
- Cross-customer detail: rejected, HTTP 404.
- Legacy `/api/accounts/` route: passed, HTTP 200.
- Live smoke test after the fix: HTTP 200 with both `CUST001` accounts.
