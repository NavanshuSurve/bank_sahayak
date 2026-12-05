"""Tests for money-movement operations.

The banking tables are unmanaged (owned by an external system), so Django's
default test database - which only applies managed migrations - cannot host
them. These tests run against the configured database inside an outer atomic
block that is always rolled back, leaving real data untouched. Run them with:

    python manage.py verify_operations
"""

import unittest
import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from . import services
from .accounts.models import Accounts
from .loans.models import Loans
from .models import Customers, CustomerProfile
from .service_requests.models import ServiceRequests
from .transactions.models import Transactions


User = get_user_model()


def unique_code(prefix):
    return f"{prefix}{uuid.uuid4().hex[:10].upper()}"


class OperationTestBase(unittest.TestCase):
    def setUp(self):
        self.outer_atomic = transaction.atomic()
        self.outer_atomic.__enter__()

        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=unique_code("CUST"),
            full_name="Test Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=unique_code("CUST"),
            full_name="Other Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        self.account = self._create_account(self.customer, "1000.00")
        self.other_account = self._create_account(self.other_customer, "500.00")

        self.user = User.objects.create_user(username=unique_code("USER"), password="pass123456789")
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)

        self.admin = User.objects.create_user(
            username=unique_code("ADMIN"),
            password="pass123456789",
            is_staff=True,
        )
        self.admin_token = Token.objects.create(user=self.admin)

        self.client = APIClient()

    def tearDown(self):
        transaction.set_rollback(True)
        self.outer_atomic.__exit__(None, None, None)

    def _create_account(self, customer, balance, currency="INR", account_status="ACTIVE"):
        return Accounts.objects.create(
            account_id=uuid.uuid4(),
            account_number=unique_code("SB"),
            customer=customer,
            account_type="SAVINGS",
            balance=balance,
            currency=currency,
            account_status=account_status,
            opened_at=timezone.now(),
        )

    def _auth(self, token=None, idempotency_key=None):
        headers = {
            "HTTP_AUTHORIZATION": f"Token {token or self.token.key}",
            "HTTP_X_BANKSAHAYAK_SERVICE_KEY": "test-only-bank-sahayak-service-key",
        }
        if idempotency_key is not None:
            headers["HTTP_IDEMPOTENCY_KEY"] = idempotency_key
        self.client.credentials(**headers)


class ServiceTests(OperationTestBase):
    def test_deposit_credits_balance_and_writes_transaction(self):
        result = services.deposit(self.account.account_number, "250.00")
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("1250.00"))
        self.assertEqual(len(result["transactions"]), 1)
        txn = result["transactions"][0]
        self.assertEqual(txn.transaction_type, "DEPOSIT")
        self.assertEqual(txn.transaction_status, "SUCCESS")

    def test_withdrawal_debits_balance(self):
        services.withdraw(self.account.account_number, "400.00", customer=self.customer)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("600.00"))

    def test_withdrawal_rejects_insufficient_funds_without_writes(self):
        with self.assertRaises(services.InsufficientFunds):
            services.withdraw(self.account.account_number, "5000.00", customer=self.customer)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("1000.00"))
        self.assertFalse(Transactions.objects.filter(account=self.account).exists())

    def test_transfer_moves_funds_and_writes_two_linked_transactions(self):
        result = services.transfer(
            self.account.account_number,
            self.other_account.account_number,
            "300.00",
            customer=self.customer,
        )
        self.account.refresh_from_db()
        self.other_account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("700.00"))
        self.assertEqual(self.other_account.balance, Decimal("800.00"))
        self.assertEqual(len(result["transactions"]), 2)
        refs = [t.reference_number for t in result["transactions"]]
        self.assertEqual(refs[0].rsplit("-", 1)[0], refs[1].rsplit("-", 1)[0])

    def test_transfer_rejects_same_account_and_currency_mismatch(self):
        with self.assertRaises(services.SameAccountTransfer):
            services.transfer(
                self.account.account_number,
                self.account.account_number,
                "10.00",
                customer=self.customer,
            )
        usd_account = self._create_account(self.other_customer, "100.00", currency="USD")
        with self.assertRaises(services.CurrencyMismatch):
            services.transfer(
                self.account.account_number,
                usd_account.account_number,
                "10.00",
                customer=self.customer,
            )


class ApiTests(OperationTestBase):
    def test_customer_can_withdraw_only_from_own_account(self):
        self._auth(idempotency_key="withdraw-1")
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "100.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self._auth(idempotency_key="withdraw-2")
        response = self.client.post(
            f"/api/accounts/{self.other_account.account_number}/withdraw/",
            {"amount": "100.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_deposit_requires_staff(self):
        self._auth(idempotency_key="deposit-denied")
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/deposit/",
            {"amount": "100.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self._auth(token=self.admin_token, idempotency_key="deposit-ok")
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/deposit/",
            {"amount": "100.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_idempotency_key_replays_response_without_second_operation(self):
        self._auth(token=self.admin_token, idempotency_key="same-key")
        url = f"/api/accounts/{self.account.account_number}/deposit/"
        first = self.client.post(url, {"amount": "100.00"}, format="json")
        second = self.client.post(url, {"amount": "100.00"}, format="json")
        self.assertEqual(first.status_code, second.status_code)
        self.assertEqual(first.data, second.data)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("1100.00"))

    def test_idempotency_key_is_required(self):
        self._auth()
        response = self.client.post(
            f"/api/accounts/{self.account.account_number}/withdraw/",
            {"amount": "100.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_transaction_filtering_and_detail_ownership(self):
        services.deposit(self.account.account_number, "50.00", description="Filtered deposit")
        self._auth()
        response = self.client.get(
            f"/api/customers/{self.customer.customer_code}/transactions/",
            {"transaction_type": "DEPOSIT"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(len(response.data["results"]), 1)

        reference = response.data["results"][0]["reference_number"]
        response = self.client.get(f"/api/transactions/{reference}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["account_number"], self.account.account_number)

        self._auth(token=Token.objects.create(user=User.objects.create_user(
            username=unique_code("LONELY"), password="pass123456789"
        )).key)
        response = self.client.get(f"/api/transactions/{reference}/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class CreateApiTests(OperationTestBase):
    def test_create_loan_request_defaults_status_pending(self):
        self._auth()
        response = self.client.post(
            "/api/loans/",
            {
                "loan_type": "HOME",
                "principal_amount": "500000.00",
                "annual_interest_rate": "9.75",
                "tenure_months": 240,
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="loan-create-operation-test",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["loan_status"], "PENDING")

        loan = Loans.objects.get(customer=self.customer, loan_type="HOME")
        self.assertEqual(loan.loan_status, "PENDING")
        self.assertEqual(loan.principal_amount, Decimal("500000.00"))
        self.assertEqual(loan.outstanding_amount, Decimal("500000.00"))

    def test_create_service_request_returns_ticket_number(self):
        self._auth()
        response = self.client.post(
            "/api/service-requests/",
            {
                "category": "CARD",
                "description": "Card blocked",
                "priority": "HIGH",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="service-request-operation-test",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        ticket_number = response.data["ticket_number"]
        self.assertTrue(ticket_number)

        service_request = ServiceRequests.objects.get(ticket_number=ticket_number)
        self.assertEqual(service_request.customer, self.customer)
        self.assertEqual(service_request.status, "OPEN")
