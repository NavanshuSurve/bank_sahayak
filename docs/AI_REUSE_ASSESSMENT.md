# AI reuse assessment

| Component | Assessment | Notes |
| --- | --- | --- |
| Orchestration loop | Requires adaptation | Django-local tool loop should move behind FastAPI guardrails |
| Tool definitions | Potentially reusable | Read-only schemas can inform FastAPI banking tools |
| Tool registry | Banking-specific | Customer-scoping is Django-bound |
| Authentication context | Banking-specific | Never pass Django tokens to an LLM |
| Prompt construction | Requires adaptation | Security rules are useful but agent-owned later |
| LiteLLM provider abstraction | Not suitable as current boundary | Legacy endpoint is disabled by default |
| Throttling | Potentially reusable concept | Current DRF throttle is local-only |
| Response handling | Requires adaptation | Future agent needs typed contracts and confirmations |

`ENABLE_LEGACY_AI=false` prevents `/api/ai/chat/` from reaching `run_chat` or
LiteLLM. The disabled response is HTTP 503 with a generic feature-disabled
message. Tests confirm `run_chat` is not invoked. No provider credentials were
configured and no external inference was called. The unregistered
`get_transaction_details` tool remains source-only.
