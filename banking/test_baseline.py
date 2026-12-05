"""Baseline authentication, ownership, and account-list regression tests."""

import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts.models import Accounts
from .models import CustomerProfile, Customers


User = get_user_model()


class AccountListBaselineTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"T{uuid.uuid4().hex[:7].upper()}",
            full_name="Test Customer",
            email=f"{uuid.uuid4().hex}@example.test",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"T{uuid.uuid4().hex[:7].upper()}",
            full_name="Other Customer",
            email=f"{uuid.uuid4().hex}@example.test",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.account = self._account(self.customer, "100.00")
        self.second_account = self._account(self.customer, "200.00")
        self.other_account = self._account(self.other_customer, "300.00")
        self.user = User.objects.create_user(
            username=f"user_{uuid.uuid4().hex[:8]}",
            password="safe-test-password-123",
        )
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)

    def _account(self, customer, balance):
        return Accounts.objects.create(
            account_id=uuid.uuid4(),
            account_number=f"T{uuid.uuid4().hex[:9].upper()}",
            customer=customer,
            account_type="SAVINGS",
            balance=balance,
            currency="INR",
            account_status="ACTIVE",
            opened_at=timezone.now(),
        )

    def authenticate(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY="test-only-bank-sahayak-service-key",
        )

    def test_authenticated_customer_gets_all_own_accounts(self):
        self.authenticate()
        response = self.client.get("/api/accounts/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["account_number"] for row in response.data},
            {self.account.account_number, self.second_account.account_number},
        )

    def test_account_list_route_remains_compatible(self):
        self.authenticate()
        response = self.client.get("/api/accounts/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_customer_cannot_receive_another_customers_account(self):
        self.authenticate()
        response = self.client.get(f"/api/accounts/{self.other_account.account_number}/")
        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_account_list_is_rejected(self):
        response = self.client.get("/api/accounts/me/")
        self.assertIn(response.status_code, {401, 403})

    def test_invalid_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token invalid-token")
        response = self.client.get("/api/accounts/me/")
        self.assertEqual(response.status_code, 403)

    def test_customer_with_no_accounts_gets_empty_list(self):
        customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"T{uuid.uuid4().hex[:7].upper()}",
            full_name="No Account Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        user = User.objects.create_user(
            username=f"empty_{uuid.uuid4().hex[:8]}",
            password="safe-test-password-123",
        )
        CustomerProfile.objects.create(user=user, customer=customer)
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get("/api/accounts/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_same_operation_key_with_different_parameters_conflicts_without_mutation(self):
        self.authenticate()
        first = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="baseline-withdraw-key",
        )
        second = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "20.00"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="baseline-withdraw-key",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.data["code"], "IDEMPOTENCY_CONFLICT")
        self.account.refresh_from_db()
        self.assertEqual(str(self.account.balance), "90.00")
