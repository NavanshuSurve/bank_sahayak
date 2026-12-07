# FastAPI agent integration guide

The Django backend is authoritative for authentication, ownership, balances,
financial execution, and idempotency. The future FastAPI orchestration layer
must use trusted server-side context; the model must never supply identity,
tokens, staff credentials, or arbitrary backend URLs.

| Tool name | Backend call | Type | Auth/context | Idempotency |
| --- | --- | --- | --- | --- |
| `banking_login` | `POST /auth/login/` | Read/auth | Public credentials from trusted session input | No |
| `banking_identity` | `GET /api/auth/me/` | Read | Django customer token | No |
| `list_accounts` | `GET /api/accounts/me/` | Read | Customer token | No |
| `get_account` | `GET /api/accounts/{account_number}/` | Read | Customer token; own account | No |
| `get_balance` | `GET /api/accounts/{account_number}/balance/` | Read | Customer token; own account | No |
| `list_transactions` | `GET /api/customers/{customer_code}/transactions/` | Read | Identity-derived customer code | No; paginated |
| `get_transaction` | `GET /api/transactions/{reference_number}/` | Read | Customer token; own record | No |
| `list_loans` | `GET /api/customers/{customer_code}/loans/` | Read | Identity-derived customer code | No; paginated |
| `get_loan_details` | `GET /api/loans/{loan_id}/` | Read | Customer token; owned loan | No |
| `list_service_requests` | `GET /api/customers/{customer_code}/service-requests/` | Read | Identity-derived customer code | No; paginated |
| `get_service_request_details` | `GET /api/service-requests/{ticket_number}/` | Read | Customer token; owned ticket | No |
| `transfer_funds` | `POST /api/accounts/{account_number}/transfer/` | Write | Customer token + service key; customer-owned source account | Required |
| `create_loan_request` | `POST /api/loans/` | Write-risk | Customer token + service key | Required |
| `create_service_request` | `POST /api/service-requests/` | Write-risk | Customer token + service key | Required |
| `list_cards` | `GET /api/cards/me/` | Read | Customer token | No; paginated and masked |
| `get_card_details` | `GET /api/cards/{card_id}/` | Read | Customer token; owned card | No; masked |
| `block_card` | `POST /api/cards/{card_id}/block/` | Write-risk | Customer token + service key; owned card | Required |
| `unblock_card` | `POST /api/cards/{card_id}/unblock/` | Write-risk | Customer token + service key; owned card | Required |
| `list_beneficiaries` | `GET /api/beneficiaries/me/` | Read | Customer token; owner-derived | No; paginated |
| `get_beneficiary_details` | `GET /api/beneficiaries/{beneficiary_id}/` | Read | Customer token; owner-derived | No; masked |
| `resolve_beneficiary` | `GET /api/beneficiaries/{beneficiary_id}/resolve/` | Sensitive read | Customer token + service key; owner-derived | No; no-store |

Financial writes remain disabled in the agent until deterministic secondary
confirmation and its security tests are complete. For a confirmed transfer,
generate one unique `Idempotency-Key`, persist it with the pending action, and
reuse it only for retries of identical parameters. Never create a replacement
key after an uncertain outcome without first resolving the original request.
Backend idempotency prevents duplicate execution; it does not prove user
confirmation.

`block_card` and `unblock_card` are disabled in the future agent until separate
voice confirmation and security controls pass. `resolve_beneficiary` must evaluate the total
pagination count: zero matches require clarification, one usable match may
proceed to transfer validation, one unusable match must be explained, and
multiple matches require explicit selection. Never choose the first result.
The resolution route additionally requires the internal service key when
integration enforcement is enabled; it is still not FastAPI-exclusive. The
target FastAPI service retains both credentials server-side.

Loan and service-request creation require separate future-agent confirmation.
The agent must not supply authoritative customer identity, set loan approval
status, invent eligibility or interest rates, or set service-request completion
status. An uncertain result must reuse the same key after checking the original
outcome rather than creating a new logical action.

The agent must authenticate through Django login, retain the token only in
trusted server-side session context, resolve identity through `/api/auth/me/`,
and never put credentials or tokens into model prompts.

Explicitly excluded: staff-only deposit, public registration, legacy Django AI
chat, beneficiary creation/edit/delete, card payments/replacement, and
arbitrary backend calls.
