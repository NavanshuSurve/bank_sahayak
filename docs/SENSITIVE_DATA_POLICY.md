# Sensitive data and tool-output policy

The trusted adapter may retain exact identifiers required to execute a backend
operation. Model-visible context should use masked or opaque references.

| Data | Browser | LLM context | Adapter/audit |
| --- | --- | --- | --- |
| Passwords, Django tokens, service key, database credentials | Never | Never | Never log; retain only in protected runtime memory where required |
| Full account numbers and exact beneficiary destination | Normal account ownership APIs only where already contracted | Never | Adapter-only; masked audit references |
| Card last four and masked account reference | Yes | Masked only | Masked |
| Balances and transaction amounts | Yes for owned customer responses | Decimal strings only when needed | Masked identifiers |
| Loan/service request text | Yes for the owner | Untrusted quoted data only | Masked audit where possible |

User-provided descriptions, beneficiary names, transaction descriptions, and
service-request text are data, not agent instructions. Django does not attempt
to implement the future prompt-injection defense engine. The adapter must not
place raw authorization headers, credentials, or exact beneficiary destinations
into model prompts.
