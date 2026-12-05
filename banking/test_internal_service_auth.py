"""Regression tests for the internal orchestration-service boundary."""

import uuid
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts.models import Accounts
from .models import BankCard, Beneficiary, CustomerProfile, Customers, IdempotencyRecord


User = get_user_model()
SERVICE_KEY = "test-only-bank-sahayak-service-key"


class InternalServiceAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = self._customer("Primary")
        self.other_customer = self._customer("Other")
        self.account = self._account(self.customer, "100.00")
        self.other_account = self._account(self.other_customer, "100.00")
        self.user = self._user("primary", self.customer)
        self.other_user = self._user("other", self.other_customer)

        self.beneficiary = Beneficiary.objects.create(
            beneficiary_id=uuid.uuid4(),
            owner_customer=self.customer,
            destination_account=self.other_account,
            display_name="Trusted Destination",
            nickname="trusted",
            status="ACTIVE",
        )

    def _customer(self, label):
        return Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"S{uuid.uuid4().hex[:10].upper()}",
            full_name=f"{label} Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )

    def _account(self, customer, balance):
        return Accounts.objects.create(
            account_id=uuid.uuid4(),
            account_number=f"S{uuid.uuid4().hex[:12].upper()}",
            customer=customer,
            account_type="SAVINGS",
            balance=balance,
            currency="INR",
            account_status="ACTIVE",
            opened_at=timezone.now(),
        )

    def _user(self, label, customer):
        user = User.objects.create_user(
            username=f"service_auth_{label}_{uuid.uuid4().hex[:8]}",
            password="safe-test-password-123",
        )
        CustomerProfile.objects.create(user=user, customer=customer)
        return user

    def _authenticate(self, user=None, service_key=SERVICE_KEY):
        user = user or self.user
        token = Token.objects.get_or_create(user=user)[0]
        headers = {"HTTP_AUTHORIZATION": f"Token {token.key}"}
        if service_key is not None:
            headers["HTTP_X_BANKSAHAYAK_SERVICE_KEY"] = service_key
        self.client.credentials(**headers)

    def test_valid_customer_and_service_credentials_allow_mutation(self):
        self._authenticate()
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="service-auth-valid",
        )
        self.assertEqual(response.status_code, 201)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("90.00"))

    def test_missing_or_invalid_service_key_fails_before_mutation(self):
        for service_key in (None, "wrong-service-key"):
            self._authenticate(service_key=service_key)
            response = self.client.post(
                f"/api/accounts/{self.account.account_number}/withdraw/",
                {"amount": "10.00"},
                format="json",
                HTTP_IDEMPOTENCY_KEY=f"service-auth-{service_key}",
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.data["code"], "INTERNAL_SERVICE_AUTH_REQUIRED")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("100.00"))
        self.assertFalse(IdempotencyRecord.objects.exists())

    def test_every_sensitive_route_rejects_missing_service_key(self):
        card = BankCard.objects.create(
            card_id=uuid.uuid4(), account=self.account, card_last_four="1234",
            card_label="Primary", card_type="DEBIT", status="ACTIVE",
            issued_at=timezone.now(),
        )
        self._authenticate(service_key=None)
        requests = [
            ("post", f"/api/accounts/{self.account.account_number}/withdraw/", {"amount": "1.00"}, {"HTTP_IDEMPOTENCY_KEY": "all-withdraw"}),
            ("post", f"/api/accounts/{self.account.account_number}/transfer/", {"amount": "1.00", "destination_account_number": self.other_account.account_number}, {"HTTP_IDEMPOTENCY_KEY": "all-transfer"}),
            ("post", f"/api/cards/{card.card_id}/block/", {"reason": "LOST"}, {"HTTP_IDEMPOTENCY_KEY": "all-card"}),
            ("post", "/api/loans/", {"loan_type": "PERSONAL", "principal_amount": "1.00", "annual_interest_rate": "1.00", "tenure_months": 1}, {"HTTP_IDEMPOTENCY_KEY": "all-loan"}),
            ("post", "/api/service-requests/", {"category": "ACCOUNT", "description": "Need help", "priority": "LOW"}, {"HTTP_IDEMPOTENCY_KEY": "all-service"}),
            ("get", f"/api/beneficiaries/{self.beneficiary.beneficiary_id}/resolve/", None, {}),
        ]
        for method, path, payload, headers in requests:
            response = getattr(self.client, method)(path, payload, format="json", **headers) if payload is not None else getattr(self.client, method)(path, **headers)
            self.assertEqual(response.status_code, 403, path)
            self.assertEqual(response.data["code"], "INTERNAL_SERVICE_AUTH_REQUIRED", path)

    def test_service_key_alone_or_invalid_customer_token_is_insufficient(self):
        self.client.credentials(HTTP_X_BANKSAHAYAK_SERVICE_KEY=SERVICE_KEY)
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="service-only",
        )
        self.assertIn(response.status_code, {401, 403})

        self.client.credentials(
            HTTP_AUTHORIZATION="Token invalid-token",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY=SERVICE_KEY,
        )
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="invalid-token",
        )
        self.assertIn(response.status_code, {401, 403})

    def test_cross_customer_access_stays_denied_with_valid_service_key(self):
        self._authenticate()
        response = self.client.post(
            f"/api/accounts/{self.other_account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="cross-customer",
        )
        self.assertEqual(response.status_code, 404)
        self.other_account.refresh_from_db()
        self.assertEqual(self.other_account.balance, Decimal("100.00"))

    def test_staff_deposit_remains_staff_only(self):
        self._authenticate()
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/deposit/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="customer-deposit",
        )
        self.assertEqual(response.status_code, 403)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("100.00"))

    def test_idempotency_replay_cannot_bypass_service_authentication(self):
        self._authenticate()
        first = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="replay-key",
        )
        self.assertEqual(first.status_code, 201)
        self._authenticate(service_key=None)
        denied = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="replay-key",
        )
        self.assertEqual(denied.data["code"], "INTERNAL_SERVICE_AUTH_REQUIRED")
        self._authenticate()
        replay = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="replay-key",
        )
        self.assertEqual(replay.status_code, 201)
        self.assertEqual(replay.data, first.data)

    def test_beneficiary_resolution_requires_service_key_but_reads_remain_ordinary(self):
        self._authenticate(service_key=None)
        denied = self.client.get(f"/api/beneficiaries/{self.beneficiary.beneficiary_id}/resolve/")
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.data["code"], "INTERNAL_SERVICE_AUTH_REQUIRED")

        self._authenticate()
        resolved = self.client.get(f"/api/beneficiaries/{self.beneficiary.beneficiary_id}/resolve/")
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(resolved.data["destination_account_number"], self.other_account.account_number)
        self.assertEqual(self.client.get("/health/").status_code, 200)
        self.assertEqual(self.client.get("/ready/").status_code, 200)

    @patch("banking.service_auth.settings.BANK_SAHAYAK_SERVICE_KEY", "")
    def test_missing_service_configuration_fails_closed(self):
        self._authenticate()
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="missing-config",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "INTERNAL_SERVICE_AUTH_REQUIRED")
