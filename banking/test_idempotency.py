"""Regression coverage for canonical idempotency and replay behavior."""

import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts.models import Accounts
from .models import CustomerProfile, Customers, IdempotencyRecord
from .transactions.models import Transactions


User = get_user_model()


class IdempotencyRegressionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"I{uuid.uuid4().hex[:9].upper()}",
            full_name="Idempotency Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.destination_customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=f"I{uuid.uuid4().hex[:9].upper()}",
            full_name="Destination Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.account = self._account(self.customer, "100.00")
        self.destination = self._account(self.destination_customer, "50.00")
        self.user = User.objects.create_user(
            username=f"idem_{uuid.uuid4().hex[:8]}", password="safe-test-password-123"
        )
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)
        self.client.defaults["HTTP_X_BANKSAHAYAK_SERVICE_KEY"] = "test-only-bank-sahayak-service-key"
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY="test-only-bank-sahayak-service-key",
        )

    def _account(self, customer, balance):
        return Accounts.objects.create(
            account_id=uuid.uuid4(),
            account_number=f"I{uuid.uuid4().hex[:12].upper()}",
            customer=customer,
            account_type="SAVINGS",
            balance=balance,
            currency="INR",
            account_status="ACTIVE",
            opened_at=timezone.now(),
        )

    def _post_withdrawal(self, key, amount="10.00", description=None):
        body = {"amount": amount}
        if description is not None:
            body["description"] = description
        return self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            body,
            format="json",
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_missing_key_does_not_create_record(self):
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Idempotency-Key header is required.")
        self.assertFalse(IdempotencyRecord.objects.exists())

    def test_identical_request_replays_status_body_and_financial_state(self):
        first = self._post_withdrawal("same-key", "10.00")
        second = self._post_withdrawal("same-key", "10.00")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, first.status_code)
        self.assertEqual(second.data, first.data)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("90.00"))
        self.assertEqual(Transactions.objects.filter(account=self.account).count(), 1)
        self.assertEqual(IdempotencyRecord.objects.count(), 1)

    def test_equivalent_decimal_replays(self):
        first = self._post_withdrawal("decimal-key", "10.00")
        second = self._post_withdrawal("decimal-key", "10")
        self.assertEqual(first.status_code, second.status_code)
        self.assertEqual(first.data, second.data)
        self.assertEqual(Transactions.objects.filter(account=self.account).count(), 1)

    def test_amount_description_and_source_conflicts_do_not_mutate(self):
        first = self._post_withdrawal("conflict-key", "10.00", "one")
        self.assertEqual(first.status_code, 201)
        for amount, description in (("20.00", "one"), ("10.00", "two")):
            response = self._post_withdrawal("conflict-key", amount, description)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.data["code"], "IDEMPOTENCY_CONFLICT")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("90.00"))
        self.assertEqual(Transactions.objects.filter(account=self.account).count(), 1)

    def test_destination_and_operation_conflicts_do_not_mutate(self):
        first = self.client.post(
            f"/api/accounts/{self.account.account_number}/transfer/",
            {"amount": "10.00", "destination_account_number": self.destination.account_number},
            format="json", HTTP_IDEMPOTENCY_KEY="destination-key",
        )
        self.assertEqual(first.status_code, 201)
        other_destination = self._account(self.destination_customer, "50.00")
        conflict = self.client.post(
            f"/api/accounts/{self.account.account_number}/transfer/",
            {"amount": "10.00", "destination_account_number": other_destination.account_number},
            format="json", HTTP_IDEMPOTENCY_KEY="destination-key",
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["code"], "IDEMPOTENCY_CONFLICT")
        operation_conflict = self._post_withdrawal("destination-key", "1.00")
        self.assertEqual(operation_conflict.status_code, 409)
        self.assertEqual(operation_conflict.data["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(Transactions.objects.filter(transaction_type="TRANSFER_OUT").count(), 1)

    def test_different_users_can_use_same_key(self):
        response = self._post_withdrawal("shared-key", "10.00")
        self.assertEqual(response.status_code, 201)
        other_user = User.objects.create_user(
            username=f"idem_other_{uuid.uuid4().hex[:8]}", password="safe-test-password-123"
        )
        other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"I{uuid.uuid4().hex[:9].upper()}",
            full_name="Other", customer_status="ACTIVE", created_at=timezone.now(),
        )
        other_account = self._account(other_customer, "100.00")
        CustomerProfile.objects.create(user=other_user, customer=other_customer)
        other_token = Token.objects.create(user=other_user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {other_token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY="test-only-bank-sahayak-service-key",
        )
        response = self.client.post(
            f"/api/accounts/{other_account.account_number}/withdraw/",
            {"amount": "10.00"}, format="json", HTTP_IDEMPOTENCY_KEY="shared-key",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(IdempotencyRecord.objects.filter(key="shared-key").count(), 2)

    def test_legacy_record_is_fail_closed(self):
        IdempotencyRecord.objects.create(
            user=self.user, key="legacy-key", operation="withdrawal",
            response_status=201, response_data={"old": "response"},
        )
        response = self._post_withdrawal("legacy-key", "10.00")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "IDEMPOTENCY_LEGACY_RECORD_UNVERIFIABLE")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("100.00"))
        self.assertEqual(Transactions.objects.filter(account=self.account).count(), 0)

    def test_invalid_request_does_not_reserve_key(self):
        response = self._post_withdrawal("invalid-key", "not-money")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(IdempotencyRecord.objects.filter(key="invalid-key").exists())
