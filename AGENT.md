# Project Permissions & Guardrails

Follow these strict boundaries for all tasks:

## Allowed Actions
- Inspect repository and machine
- Install compatible Python (subject to system permissions)
- Create `.venv` and install required Python dependencies
- Create/update `requirements.txt`, `.gitignore`, and `.env.example`
- Set up local PostgreSQL with safe configuration
- Run Django initialization checks
- Document external schema requirements

## Restricted Actions (DO NOT PERFORM YET)
- Do NOT create replacement banking ledger tables
- Do NOT modify existing banking models
- Do NOT modify transaction logic
- Do NOT implement new banking features

If a task requires any restricted action, stop and ask for explicit approval first.