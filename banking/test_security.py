"""Configuration, authentication-boundary, AI-isolation, and throttle tests."""

import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts.models import Accounts
from .models import CustomerProfile, Customers
from .throttles import AuthenticatedBankingThrottle, LoginThrottle


User = get_user_model()


class SecurityBoundaryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"S{uuid.uuid4().hex[:8].upper()}",
            full_name="Security Test Customer",
            email=f"{uuid.uuid4().hex}@example.test",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"S{uuid.uuid4().hex[:8].upper()}",
            full_name="Other Security Customer",
            email=f"{uuid.uuid4().hex}@example.test",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.account = Accounts.objects.create(
            account_id=uuid.uuid4(),
            account_number=f"S{uuid.uuid4().hex[:10].upper()}",
            customer=self.customer,
            account_type="SAVINGS",
            balance="100.00",
            currency="INR",
            account_status="ACTIVE",
            opened_at=timezone.now(),
        )
        self.user = User.objects.create_user(
            username=f"security_{uuid.uuid4().hex[:8]}",
            password="safe-test-password-123",
        )
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)

    def authenticate(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_public_registration_cannot_claim_another_customer_identity(self):
        username = f"untrusted_{uuid.uuid4().hex[:8]}"
        before = User.objects.count(), CustomerProfile.objects.count(), Token.objects.count()
        response = self.client.post(
            "/auth/register/",
            {
                "username": username,
                "password": "safe-test-password-123",
                "customer_code": self.other_customer.customer_code,
                "is_staff": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(before, (User.objects.count(), CustomerProfile.objects.count(), Token.objects.count()))
        self.assertFalse(User.objects.filter(username=username).exists())

    def test_disabled_ai_does_not_invoke_provider_or_orchestrator(self):
        self.authenticate()
        with patch("ai.views.run_chat") as run_chat:
            response = self.client.post(
                "/api/ai/chat/",
                {"message": "What is my balance?"},
                format="json",
            )
        self.assertEqual(response.status_code, 503)
        run_chat.assert_not_called()

    def test_login_throttle_returns_429(self):
        cache.clear()
        with patch.object(LoginThrottle, "THROTTLE_RATES", {"login": "1/min"}):
            first = self.client.post(
                "/auth/login/",
                {"username": "not-a-user", "password": "wrong-password"},
                format="json",
            )
            second = self.client.post(
                "/auth/login/",
                {"username": "not-a-user", "password": "wrong-password"},
                format="json",
            )
        self.assertEqual(first.status_code, 401)
        self.assertEqual(second.status_code, 429)

    def test_authenticated_banking_throttle_returns_429(self):
        cache.clear()
        self.authenticate()
        with patch.object(
            AuthenticatedBankingThrottle,
            "THROTTLE_RATES",
            {"banking": "1/min"},
        ):
            first = self.client.get(f"/api/accounts/{self.account.account_number}/")
            second = self.client.get(f"/api/accounts/{self.account.account_number}/")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
