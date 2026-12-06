"""Pluggable OTP delivery for approval requests.

Only delivery is pluggable: storage, expiry and verification always live in
the approval services. The console backend exists for local development and
must never be used where its output is visible to anyone but the customer.
"""

import secrets

from django.conf import settings
from django.utils.module_loading import import_string


class BaseOTPBackend:
    """Interface implemented by OTP delivery backends."""

    def send(self, *, user, approval, code):
        raise NotImplementedError


class ConsoleOTPBackend(BaseOTPBackend):
    """Development backend: prints the OTP to the server console."""

    def send(self, *, user, approval, code):
        print(
            f"\n[APPROVAL OTP] {approval.operation} for "
            f"{user.get_username()}: {code}\n",
            flush=True,
        )


def get_otp_backend():
    return import_string(settings.APPROVAL_OTP_BACKEND)()


def uses_console_backend():
    return settings.APPROVAL_OTP_BACKEND.endswith("ConsoleOTPBackend")


def generate_otp():
    """Return the fixed demo code for the console backend, else a random one."""
    if uses_console_backend() and settings.APPROVAL_DEV_OTP_CODE:
        return settings.APPROVAL_DEV_OTP_CODE
    return f"{secrets.randbelow(1_000_000):06d}"
