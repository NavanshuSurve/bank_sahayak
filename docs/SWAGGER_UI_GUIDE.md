# Swagger UI frontend handover

Start the local backend:

```bash
python manage.py runserver 127.0.0.1:8000
```

Inspect the complete API interactively at:

[http://127.0.0.1:8000/api/docs/](http://127.0.0.1:8000/api/docs/)

Supporting artifacts:

- [OpenAPI JSON](http://127.0.0.1:8000/api/schema/)
- [ReDoc](http://127.0.0.1:8000/api/redoc/)
- [Generated OpenAPI file](openapi.yaml)
- [Frontend API handover](FRONTEND_API_HANDOVER.md)
- [Agent capability manifest](integration/banking_tools.json)

The schema documents request payloads, response payloads, authentication,
pagination, decimal-string money fields, idempotency headers, and
`X-BankSahayak-Service-Key` on protected integration routes. Swagger UI is a
local inspection tool; never paste real credentials or service keys into a
shared environment.
