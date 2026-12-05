# AI-specific backend inventory

The Django backend contains an AI endpoint, but no external inference was used
for this baseline and no synthetic financial data was sent to a provider.

## Components

- Endpoint: `POST /api/ai/chat/`
- View: `ai/views.py`
- Orchestration loop: `ai/orchestrator.py`
- LiteLLM wrapper: `ai/services.py`
- Security prompt: `ai/prompts.py`
- Tool registry: `ai/tools/registry.py`
- Throttle: `ai/throttles.py`, configured at 20 requests/minute

## Registered read-only tools

- `get_accounts`
- `get_transactions`
- `get_loans`
- `get_service_requests`

Handlers derive the customer from authenticated request context. The system
prompt forbids credential disclosure, cross-customer access, and banking
mutations.

`get_transaction_details` is defined but not registered in `TOOL_REGISTRY`, so
it is unreachable by the model.

The target architecture places AI orchestration in a separate FastAPI service.
No provider activation, mutation path, or removal was performed here.
