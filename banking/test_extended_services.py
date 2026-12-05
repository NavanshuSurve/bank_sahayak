import uuid
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .loans.models import Loans
from .models import CustomerProfile, Customers
from .service_requests.models import ServiceRequests


User = get_user_model()


class ExtendedServicesTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_X_BANKSAHAYAK_SERVICE_KEY"] = "test-only-bank-sahayak-service-key"
        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"E{uuid.uuid4().hex[:9].upper()}",
            full_name="Extended Services Customer", customer_status="ACTIVE", created_at=timezone.now(),
        )
        self.other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"E{uuid.uuid4().hex[:9].upper()}",
            full_name="Other Extended Customer", customer_status="ACTIVE", created_at=timezone.now(),
        )
        self.user = User.objects.create_user(username=f"extended_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY="test-only-bank-sahayak-service-key",
        )

    def loan_payload(self, **overrides):
        payload = {
            "loan_type": "PERSONAL", "principal_amount": "50000.00",
            "annual_interest_rate": "12.50", "tenure_months": 24,
        }
        payload.update(overrides)
        return payload

    def request_payload(self, **overrides):
        payload = {"category": "ACCOUNT", "description": "Please provide a statement", "priority": "LOW"}
        payload.update(overrides)
        return payload

    def test_loan_creation_is_idempotent_and_conflicts_on_changed_parameters(self):
        first = self.client.post("/api/loans/", self.loan_payload(principal_amount="100.00"), format="json", HTTP_IDEMPOTENCY_KEY="loan-key")
        retry = self.client.post("/api/loans/", self.loan_payload(principal_amount="100"), format="json", HTTP_IDEMPOTENCY_KEY="loan-key")
        conflict = self.client.post("/api/loans/", self.loan_payload(principal_amount="200.00"), format="json", HTTP_IDEMPOTENCY_KEY="loan-key")
        cross_operation = self.client.post("/api/service-requests/", self.request_payload(), format="json", HTTP_IDEMPOTENCY_KEY="loan-key")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data, retry.data)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(cross_operation.status_code, 409)
        self.assertEqual(Loans.objects.filter(customer=self.customer).count(), 1)
        loan = Loans.objects.get(customer=self.customer)
        self.assertEqual(loan.loan_status, "PENDING")
        self.assertEqual(loan.outstanding_amount, Decimal("100.00"))

    def test_loan_validation_identity_and_detail_privacy(self):
        invalid = self.client.post("/api/loans/", self.loan_payload(principal_amount="-1.00"), format="json", HTTP_IDEMPOTENCY_KEY="invalid-loan")
        override = self.client.post("/api/loans/", self.loan_payload(loan_status="APPROVED"), format="json", HTTP_IDEMPOTENCY_KEY="override-loan")
        missing_key = self.client.post("/api/loans/", self.loan_payload(), format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.data["code"], "VALIDATION_ERROR")
        self.assertEqual(override.status_code, 400)
        self.assertEqual(missing_key.status_code, 400)
        self.assertEqual(Loans.objects.count(), 0)
        created = self.client.post("/api/loans/", self.loan_payload(), format="json", HTTP_IDEMPOTENCY_KEY="detail-loan")
        loan_id = created.data["loan_id"] if "loan_id" in created.data else Loans.objects.get(customer=self.customer).loan_id
        detail = self.client.get(f"/api/loans/{loan_id}/")
        self.assertEqual(detail.status_code, 200)
        other_user = User.objects.create_user(username=f"other_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
        CustomerProfile.objects.create(user=other_user, customer=self.other_customer)
        other_token = Token.objects.create(user=other_user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        self.assertEqual(self.client.get(f"/api/loans/{loan_id}/").status_code, 404)

    def test_service_request_creation_replays_ticket_and_rejects_conflicts(self):
        first = self.client.post("/api/service-requests/", self.request_payload(), format="json", HTTP_IDEMPOTENCY_KEY="request-key")
        retry = self.client.post("/api/service-requests/", self.request_payload(), format="json", HTTP_IDEMPOTENCY_KEY="request-key")
        conflict = self.client.post("/api/service-requests/", self.request_payload(description="Different"), format="json", HTTP_IDEMPOTENCY_KEY="request-key")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data, retry.data)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(ServiceRequests.objects.filter(customer=self.customer).count(), 1)
        self.assertEqual(first.data["status"], "OPEN")
        self.assertTrue(first.data["ticket_number"])

    def test_service_request_validation_and_ticket_detail_privacy(self):
        invalid = self.client.post("/api/service-requests/", self.request_payload(description=""), format="json", HTTP_IDEMPOTENCY_KEY="invalid-request")
        override = self.client.post("/api/service-requests/", self.request_payload(status="CLOSED"), format="json", HTTP_IDEMPOTENCY_KEY="override-request")
        missing_key = self.client.post("/api/service-requests/", self.request_payload(), format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(override.status_code, 400)
        self.assertEqual(missing_key.status_code, 400)
        self.assertEqual(ServiceRequests.objects.count(), 0)
        created = self.client.post("/api/service-requests/", self.request_payload(), format="json", HTTP_IDEMPOTENCY_KEY="detail-request")
        ticket = created.data["ticket_number"]
        self.assertEqual(self.client.get(f"/api/service-requests/{ticket}/").status_code, 200)
        other_user = User.objects.create_user(username=f"other_ticket_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
        CustomerProfile.objects.create(user=other_user, customer=self.other_customer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=other_user).key}")
        self.assertEqual(self.client.get(f"/api/service-requests/{ticket}/").status_code, 404)

    def test_loan_and_service_request_lists_are_paginated_and_owned(self):
        for index in range(21):
            Loans.objects.create(
                loan_id=uuid.uuid4(), customer=self.customer, loan_type="PERSONAL",
                principal_amount="100.00", annual_interest_rate="1.00", tenure_months=12,
                outstanding_amount="100.00", loan_status="PENDING", created_at=timezone.now(),
            )
            ServiceRequests.objects.create(
                request_id=uuid.uuid4(), ticket_number=f"EXT-{uuid.uuid4().hex[:12].upper()}",
                customer=self.customer, category="ACCOUNT", description=f"Request {index}", priority="LOW",
                status="OPEN", created_at=timezone.now(), updated_at=timezone.now(),
            )
        for endpoint in (
            f"/api/customers/{self.customer.customer_code}/loans/",
            f"/api/customers/{self.customer.customer_code}/service-requests/",
        ):
            response = self.client.get(endpoint)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["count"], 21)
            self.assertEqual(len(response.data["results"]), 20)

    def test_creation_rolls_back_when_response_persistence_fails(self):
        from .loans.serializers import LoanCreateSerializer
        from .service_requests.serializers import ServiceRequestCreateSerializer

        loan_create = LoanCreateSerializer.create
        request_create = ServiceRequestCreateSerializer.create

        def fail_loan(self, validated_data):
            loan = loan_create(self, validated_data)
            raise RuntimeError("injected loan persistence failure")

        def fail_request(self, validated_data):
            service_request = request_create(self, validated_data)
            raise RuntimeError("injected request persistence failure")

        with patch.object(LoanCreateSerializer, "create", fail_loan):
            with self.assertRaises(RuntimeError):
                self.client.post("/api/loans/", self.loan_payload(), format="json", HTTP_IDEMPOTENCY_KEY="rollback-loan")
        with patch.object(ServiceRequestCreateSerializer, "create", fail_request):
            with self.assertRaises(RuntimeError):
                self.client.post("/api/service-requests/", self.request_payload(), format="json", HTTP_IDEMPOTENCY_KEY="rollback-request")
        self.assertEqual(Loans.objects.count(), 0)
        self.assertEqual(ServiceRequests.objects.count(), 0)
