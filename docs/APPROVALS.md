# Human-in-the-loop approvals

AI-initiated banking writes never execute directly. The AI prepares an
approval, the customer authorizes it in an isolated approval window, and only
then does the banking service run.

## Security invariants

- The AI only ever receives an `approval_id` and status. It never sees a
  password, OTP, approval token or the verification database row.
- Password and OTP are posted by the UI directly to the approval endpoints.
  They are never placed in chat messages, tool arguments, tool results,
  React state, events or logs.
- The OTP is stored as a salted hash, expires after
  `APPROVAL_OTP_TTL_SECONDS`, is single-use and is attempt-limited.
- Approval verification and the banking operation are separate
  transactions. The operation and its stored receipt share one transaction,
  and an approval is consumed at most once: retries replay the receipt.
- The approval screen is rendered from stored, validated payloads, never
  from model-authored text.

## Risk tiers

| Tier | Operations | Human verification |
| --- | --- | --- |
| LOW | service request | explicit confirm |
| MEDIUM | card block/unblock, loan request | OTP |
| HIGH | transfer, withdrawal | login password + OTP |

Tiers, TTLs and limits live in `banking/approvals/policy.py`. The per-operation
and daily amount limits are `APPROVAL_MAX_OPERATION_AMOUNT` and
`APPROVAL_DAILY_OPERATION_LIMIT`.

## Flow

1. The LLM calls a write tool (`transfer_money`, `withdraw_money`,
   `block_card`, `unblock_card`, `create_loan_request`,
   `create_service_request`).
2. `banking.approvals.services.create_approval` runs policy preflight and
   stores a `PENDING` approval.
3. The chat renders an `<approval-box>` from the tool result.
4. `GET /api/approvals/<id>/` returns deterministic review data.
5. `POST /api/approvals/<id>/otp/` delivers an OTP when the tier requires one.
6. `POST /api/approvals/<id>/approve/` verifies the credentials and executes
   the operation through the same service layer as the public write APIs.
7. `POST /api/ai/approval-summary/` lets the LLM phrase the stored receipt
   (with a deterministic fallback when the AI service is unavailable).

`POST /api/approvals/<id>/deny/` cancels a pending approval.

## Approval endpoints

All require the customer's own authentication and are scoped to that
customer. They are throttled by `ApprovalVerificationThrottle`.

```http
GET  /api/approvals/<approval_id>/
POST /api/approvals/<approval_id>/otp/
POST /api/approvals/<approval_id>/approve/
     {"confirm": true, "password": "...", "otp": "..."}
POST /api/approvals/<approval_id>/deny/
     {"reason": "optional"}
```

`approve/` returns the stored outcome:

```json
{
  "approval_id": "...",
  "operation": "card_block",
  "status": "EXECUTED",
  "receipt": {"card_last_four": "4242", "status": "BLOCKED"},
  "follow_up": {"approval_id": "...", "endpoint": "/api/ai/approval-summary/"}
}
```

## OTP delivery

Delivery is pluggable through `APPROVAL_OTP_BACKEND`. The prototype default is
`banking.approvals.otp.ConsoleOTPBackend`: it prints the OTP to the Django
server console. In debug mode `APPROVAL_DEV_OTP_CODE` (default `123456`) is
used and only honoured by the console backend. A real SMS/email backend only
needs to implement `BaseOTPBackend.send`.

## Frontend

`frontend/src/components/ApprovalBox.jsx` renders the box inside the chat for
any tool result with `status: "pending_approval"`. It uses uncontrolled inputs
for the password/OTP, clears them before sending, and never forwards them to
the LLM. On completion it calls `POST /api/ai/approval-summary/` and displays
the assistant's phrasing of the receipt.

## Operations

- Apply the schema with `python manage.py migrate` (two new tables:
  `banking_approvalrequest`, `banking_approvalevent`).
- Restart the Django server after changing tools or prompts.
- The deposit endpoint is intentionally not exposed as an AI tool: it is
  admin-only in the banking API.
