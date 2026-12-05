import uuid
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts.models import Accounts
from .loans.models import Loans
from .models import CustomerProfile, Customers
from .service_requests.models import ServiceRequests
from .transactions.models import Transactions


User = get_user_model()


class ApiStandardizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"A{uuid.uuid4().hex[:9].upper()}",
            full_name="API Contract Customer", customer_status="ACTIVE", created_at=timezone.now(),
        )
        self.account = Accounts.objects.create(
            account_id=uuid.uuid4(), account_number=f"A{uuid.uuid4().hex[:12].upper()}",
            customer=self.customer, account_type="SAVINGS", balance="5220.00", currency="INR",
            account_status="ACTIVE", opened_at=timezone.now(),
        )
        self.user = User.objects.create_user(username=f"api_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)
        self.client.defaults["HTTP_X_BANKSAHAYAK_SERVICE_KEY"] = "test-only-bank-sahayak-service-key"
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_monetary_values_are_decimal_strings(self):
        detail = self.client.get(f"/api/accounts/{self.account.account_number}/")
        balance = self.client.get(f"/api/accounts/{self.account.account_number}/balance/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(balance.status_code, 200)
        self.assertIsInstance(detail.data["balance"], str)
        self.assertIsInstance(balance.data["balance"], str)
        self.assertEqual(detail.data["balance"], "5220.00")
        self.assertEqual(balance.data["balance"], "5220.00")

    def test_transaction_pagination_and_filter_validation(self):
        for index in range(25):
            Transactions.objects.create(
                transaction_id=uuid.uuid4(), reference_number=f"API-{uuid.uuid4().hex[:16].upper()}",
                account=self.account, transaction_type="DEPOSIT", amount=Decimal("1.00"),
                description=f"Row {index}", transaction_status="SUCCESS", occurred_at=timezone.now(),
            )
        response = self.client.get(f"/api/customers/{self.customer.customer_code}/transactions/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"count", "next", "previous", "results"})
        self.assertEqual(response.data["count"], 25)
        self.assertEqual(len(response.data["results"]), 20)
        self.assertIsInstance(response.data["results"][0]["amount"], str)

        invalid = self.client.get(
            f"/api/customers/{self.customer.customer_code}/transactions/?min_amount=20&max_amount=10"
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.data["code"], "VALIDATION_ERROR")

        unknown = self.client.get(
            f"/api/customers/{self.customer.customer_code}/transactions/?unexpected=x"
        )
        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(unknown.data["code"], "VALIDATION_ERROR")

    def test_loan_and_service_request_lists_are_paginated(self):
        for index in range(21):
            Loans.objects.create(
                loan_id=uuid.uuid4(), customer=self.customer, loan_type="HOME",
                principal_amount="100.00", annual_interest_rate="9.50", tenure_months=12,
                outstanding_amount="100.00", loan_status="PENDING", created_at=timezone.now(),
            )
            ServiceRequests.objects.create(
                request_id=uuid.uuid4(), ticket_number=f"API-{uuid.uuid4().hex[:12].upper()}",
                customer=self.customer, category="CARD", description=f"Request {index}", priority="LOW",
                status="OPEN", created_at=timezone.now(), updated_at=timezone.now(),
            )
        for path in (
            f"/api/customers/{self.customer.customer_code}/loans/",
            f"/api/customers/{self.customer.customer_code}/service-requests/",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(set(response.data), {"count", "next", "previous", "results"})
            self.assertEqual(response.data["count"], 21)
            self.assertEqual(len(response.data["results"]), 20)

    def test_machine_readable_errors_and_identity_contract(self):
        missing = self.client.get("/api/accounts/does-not-exist/")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.data["code"], "RESOURCE_NOT_FOUND")
        identity = self.client.get("/api/auth/me/")
        self.assertEqual(identity.status_code, 200)
        self.assertEqual(identity.data["customer_code"], self.customer.customer_code)
        self.assertNotIn("token", identity.data)
        self.assertNotIn("password", identity.data)

    def test_health_and_readiness_do_not_require_authentication(self):
        self.client.credentials()
        health = self.client.get("/health/")
        ready = self.client.get("/ready/")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.data, {"status": "ok"})
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.data["status"], "ready")
        with patch("banking.health.connection.cursor", side_effect=Exception("hidden")):
            unavailable = self.client.get("/ready/")
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(unavailable.data["status"], "not_ready")
        self.assertNotIn("hidden", str(unavailable.data))
