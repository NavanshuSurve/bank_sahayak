from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class ClientRateThrottle(SimpleRateThrottle):
    """IP-based throttle for public endpoints such as login."""

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class LoginThrottle(ClientRateThrottle):
    scope = "login"


class RegistrationThrottle(ClientRateThrottle):
    scope = "registration"


class AuthenticatedBankingThrottle(UserRateThrottle):
    scope = "banking"


class FinancialMutationThrottle(UserRateThrottle):
    scope = "financial_mutation"


class ApprovalVerificationThrottle(UserRateThrottle):
    """Limits password/OTP attempts against approval requests."""

    scope = "approval"
