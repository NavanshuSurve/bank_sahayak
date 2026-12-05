# Security configuration baseline

## Resolved configuration defects

- The active Django `SECRET_KEY` is now read from `DJANGO_SECRET_KEY`; no
  active secret remains in `config/settings.py`.
- `DJANGO_DEBUG` defaults to `false`.
- `DJANGO_ALLOWED_HOSTS` defaults to `localhost,127.0.0.1`.
- `ALLOW_PUBLIC_REGISTRATION` and `ENABLE_LEGACY_AI` default to `false`.
- AI provider/model/API-base/timeout/token settings remain environment-driven.
- Explicit parsing rejects malformed boolean, integer, and float settings.
- Login, registration, general banking, financial mutation, and AI throttle
  rates are configurable through environment variables.

The local ignored `.env` contains a newly generated secret different from the
previously committed development secret. The old secret remains in Git history;
removing it from current source does not remove it from history. Git history was
not rewritten.

## Localhost limitations

The demo uses HTTP and non-secure cookies on localhost so the documented local
workflow remains usable. In-process DRF throttling is not a distributed security
boundary. The console email backend is development-only.

## Production requirements

Production deployment must use a secret manager, `DEBUG=false`, explicit trusted
hosts, HTTPS termination and redirects, secure cookies, HSTS after domain
validation, a production email backend, centralized throttling, and separate
database/network policy. Do not copy the local `.env` to production.
