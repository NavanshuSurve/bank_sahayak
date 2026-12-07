"""Tests for the human-in-the-loop approval workflow."""

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from ai.exceptions import AIServiceError, ToolInputError
from ai.tools.executor import execute_tool
from banking.accounts.models import Accounts
from banking.models import BankCard, CustomerProfile, Customers
from banking.service_requests.models import ServiceRequests

from . import services
from .exceptions import (
    ApprovalError,
    ApprovalExpired,
    ApprovalNotFound,
    ApprovalPolicyViolation,
    ApprovalStateInvalid,
    ApprovalVerificationFailed,
)
from .models import ApprovalRequest
from .otp import BaseOTPBackend

User = get_user_model()

PASSWORD = "pass123456789"


class RecordingOTPBackend(BaseOTPBackend):
    """Captures the generated OTP instead of printing it during tests."""

    last_code = None

    def send(self, *, user, approval, code):
        RecordingOTPBackend.last_code = code


def unique_code(prefix):
    return f"{prefix}{uuid.uuid4().hex[:10].upper()}"


@override_settings(
    APPROVAL_OTP_BACKEND="banking.approvals.tests.RecordingOTPBackend",
)
class ApprovalTestBase(TestCase):
    def setUp(self):
        RecordingOTPBackend.last_code = None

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
        self.destination = self._create_account(self.other_customer, "500.00")

        self.user = User.objects.create_user(
            username=unique_code("USER"),
            password=PASSWORD,
        )
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)

        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}"
        )

    def _create_account(self, customer, balance):
        return Accounts.objects.create(
            account_id=uuid.uuid4(),
            account_number=unique_code("SB"),
            customer=customer,
            account_type="SAVINGS",
            balance=balance,
            currency="INR",
            account_status="ACTIVE",
            opened_at=timezone.now(),
        )

    def _create_card(self):
        return BankCard.objects.create(
            card_id=uuid.uuid4(),
            account=self.account,
            card_last_four="4242",
            card_label="Primary debit",
            issued_at=timezone.now(),
        )

    def _transfer_payload(self, amount="100.00"):
        return {
            "from_account_number": self.account.account_number,
            "destination_account_number": self.destination.account_number,
            "amount": amount,
            "description": "Test transfer",
        }

    def _approval(self, operation="transfer", payload=None):
        return services.create_approval(
            customer=self.customer,
            operation=operation,
            payload=payload or self._transfer_payload(),
        )

    def _approve(self, approval, **kwargs):
        return services.approve(
            approval.approval_id,
            customer=self.customer,
            user=self.user,
            **kwargs,
        )

    def _request_otp(self, approval):
        services.request_otp(
            approval.approval_id,
            customer=self.customer,
            user=self.user,
        )
        return RecordingOTPBackend.last_code


class HighRiskApprovalTests(ApprovalTestBase):
    def test_transfer_needs_password_and_otp_then_executes_once(self):
        approval = self._approval()
        otp = self._request_otp(approval)

        with self.assertRaises(ApprovalVerificationFailed):
            self._approve(
                approval,
                password="wrong-password",
                otp=otp,
                confirm=True,
            )

        with self.assertRaises(ApprovalVerificationFailed):
            self._approve(
                approval,
                password=PASSWORD,
                otp="000000",
                confirm=True,
            )

        result = self._approve(
            approval,
            password=PASSWORD,
            otp=otp,
            confirm=True,
        )
        self.assertEqual(result.status, ApprovalRequest.Status.EXECUTED)

        self.account.refresh_from_db()
        self.destination.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("900.00"))
        self.assertEqual(self.destination.balance, Decimal("600.00"))

        # Replaying the same approval must return the stored receipt and
        # must not move money again.
        replay = self._approve(
            approval,
            password=PASSWORD,
            otp=otp,
            confirm=True,
        )
        self.assertEqual(replay.approval_id, result.approval_id)
        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("900.00"))

    def test_amount_limit_blocks_creation(self):
        with override_settings(
            APPROVAL_MAX_OPERATION_AMOUNT=Decimal("50")
        ):
            with self.assertRaises(ApprovalPolicyViolation):
                self._approval(
                    payload=self._transfer_payload(amount="100.00")
                )

    def test_approval_is_scoped_to_its_owner(self):
        approval = self._approval()

        with self.assertRaises(ApprovalNotFound):
            services.get_approval(
                approval.approval_id,
                customer=self.other_customer,
                user=self.user,
            )

    def test_expired_approval_cannot_be_approved(self):
        approval = self._approval()
        ApprovalRequest.objects.filter(
            approval_id=approval.approval_id
        ).update(expires_at=timezone.now() - timedelta(minutes=1))

        with self.assertRaises(ApprovalExpired):
            self._approve(approval, confirm=True)

    def test_denied_approval_cannot_execute(self):
        approval = self._approval()
        services.deny(
            approval.approval_id,
            customer=self.customer,
            user=self.user,
        )

        with self.assertRaises(ApprovalStateInvalid):
            self._approve(approval, confirm=True)


class MediumRiskApprovalTests(ApprovalTestBase):
    def test_card_block_needs_otp_only(self):
        card = self._create_card()
        approval = self._approval(
            operation="card_block",
            payload={
                "card_id": str(card.card_id),
                "card_label": card.card_label,
                "card_last_four": card.card_last_four,
                "reason": "LOST",
            },
        )

        with self.assertRaises(ApprovalStateInvalid):
            self._approve(approval, confirm=True)

        otp = self._request_otp(approval)
        result = self._approve(approval, otp=otp, confirm=True)

        self.assertEqual(result.status, ApprovalRequest.Status.EXECUTED)
        card.refresh_from_db()
        self.assertEqual(card.status, BankCard.Status.BLOCKED)

    def test_card_unblock_needs_otp_and_clears_block_metadata(self):
        card = self._create_card()
        card.status = BankCard.Status.BLOCKED
        card.blocked_at = timezone.now()
        card.block_reason = "LOST"
        card.save(
            update_fields=[
                "status",
                "blocked_at",
                "block_reason",
                "updated_at",
            ]
        )
        approval = self._approval(
            operation="card_unblock",
            payload={
                "card_id": str(card.card_id),
                "card_label": card.card_label,
                "card_last_four": card.card_last_four,
                "previous_block_reason": "LOST",
            },
        )

        with self.assertRaises(ApprovalStateInvalid):
            self._approve(approval, confirm=True)

        otp = self._request_otp(approval)
        result = self._approve(approval, otp=otp, confirm=True)

        self.assertEqual(result.status, ApprovalRequest.Status.EXECUTED)
        card.refresh_from_db()
        self.assertEqual(card.status, BankCard.Status.ACTIVE)
        self.assertIsNone(card.blocked_at)
        self.assertIsNone(card.block_reason)

    def test_card_unblock_policy_rejects_an_active_card(self):
        card = self._create_card()

        with self.assertRaises(ApprovalPolicyViolation):
            self._approval(
                operation="card_unblock",
                payload={
                    "card_id": str(card.card_id),
                    "card_label": card.card_label,
                    "card_last_four": card.card_last_four,
                },
            )

    def test_wrong_otp_attempts_lock_the_approval(self):
        card = self._create_card()
        approval = self._approval(
            operation="card_block",
            payload={
                "card_id": str(card.card_id),
                "card_label": card.card_label,
                "card_last_four": card.card_last_four,
                "reason": "LOST",
            },
        )
        self._request_otp(approval)

        with override_settings(
            APPROVAL_OTP_MAX_ATTEMPTS=1,
            APPROVAL_AUTH_MAX_ATTEMPTS=1,
        ):
            with self.assertRaises(ApprovalVerificationFailed):
                self._approve(approval, otp="000000", confirm=True)

        approval.refresh_from_db()
        self.assertEqual(approval.status, ApprovalRequest.Status.DENIED)


class LowRiskApprovalTests(ApprovalTestBase):
    def test_service_request_needs_only_explicit_confirmation(self):
        approval = self._approval(
            operation="service_request_create",
            payload={
                "category": "CARD",
                "description": "My card is not working.",
                "priority": "HIGH",
            },
        )

        with self.assertRaises(ApprovalError):
            self._approve(approval)

        result = self._approve(approval, confirm=True)

        self.assertEqual(result.status, ApprovalRequest.Status.EXECUTED)
        self.assertEqual(ServiceRequests.objects.count(), 1)


class ApprovalAPITests(ApprovalTestBase):
    def test_full_approval_flow_over_http(self):
        approval = self._approval()
        base = f"/api/approvals/{approval.approval_id}/"

        detail = self.client.get(base)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["status"], "PENDING")
        self.assertTrue(detail.data["auth"]["password_required"])

        otp_response = self.client.post(f"{base}otp/")
        self.assertEqual(otp_response.status_code, 200)
        otp = RecordingOTPBackend.last_code
        self.assertNotIn(otp, otp_response.content.decode())

        approve = self.client.post(
            f"{base}approve/",
            {
                "confirm": True,
                "password": PASSWORD,
                "otp": otp,
            },
            format="json",
        )
        self.assertEqual(approve.status_code, 200)
        self.assertEqual(approve.data["status"], "EXECUTED")
        self.assertNotIn(PASSWORD, approve.content.decode())

        replay = self.client.post(
            f"{base}approve/",
            {"confirm": True},
            format="json",
        )
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(
            replay.data["receipt"],
            approve.data["receipt"],
        )

    def test_summary_rejects_pending_approval(self):
        approval = self._approval()

        response = self.client.post(
            "/api/ai/approval-summary/",
            {"approval_id": str(approval.approval_id)},
            format="json",
        )

        self.assertEqual(response.status_code, 409)

    def test_summary_endpoint_falls_back_without_ai(self):
        approval = self._approval(
            operation="service_request_create",
            payload={
                "category": "CARD",
                "description": "My card is not working.",
                "priority": "HIGH",
            },
        )
        services.approve(
            approval.approval_id,
            customer=self.customer,
            user=self.user,
            confirm=True,
        )

        with patch(
            "ai.summarizer.generate_response",
            side_effect=AIServiceError("unavailable"),
        ):
            response = self.client.post(
                "/api/ai/approval-summary/",
                {"approval_id": str(approval.approval_id)},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "EXECUTED")
        self.assertTrue(response.data["reply"])

    def test_card_block_tool_http_flow(self):
        card = self._create_card()

        tool_result = execute_tool(
            tool_name="block_card",
            raw_arguments=json.dumps(
                {"card_last_four": card.card_last_four, "reason": "LOST"}
            ),
            customer=self.customer,
        )
        base = f"/api/approvals/{tool_result['approval_id']}/"

        otp_response = self.client.post(f"{base}otp/")
        self.assertEqual(otp_response.status_code, 200)
        otp = RecordingOTPBackend.last_code

        approve = self.client.post(
            f"{base}approve/",
            {"confirm": True, "otp": otp},
            format="json",
        )
        self.assertEqual(approve.status_code, 200)
        self.assertEqual(approve.data["status"], "EXECUTED")

        card.refresh_from_db()
        self.assertEqual(card.status, BankCard.Status.BLOCKED)

    def test_card_unblock_tool_http_flow(self):
        card = self._create_card()
        card.status = BankCard.Status.BLOCKED
        card.blocked_at = timezone.now()
        card.block_reason = "LOST"
        card.save(
            update_fields=[
                "status",
                "blocked_at",
                "block_reason",
                "updated_at",
            ]
        )

        tool_result = execute_tool(
            tool_name="unblock_card",
            raw_arguments=json.dumps(
                {"card_last_four": card.card_last_four}
            ),
            customer=self.customer,
        )
        base = f"/api/approvals/{tool_result['approval_id']}/"

        otp_response = self.client.post(f"{base}otp/")
        self.assertEqual(otp_response.status_code, 200)
        otp = RecordingOTPBackend.last_code

        approve = self.client.post(
            f"{base}approve/",
            {"confirm": True, "otp": otp},
            format="json",
        )
        self.assertEqual(approve.status_code, 200)
        self.assertEqual(approve.data["status"], "EXECUTED")

        card.refresh_from_db()
        self.assertEqual(card.status, BankCard.Status.ACTIVE)

    def test_other_user_cannot_see_the_approval(self):
        approval = self._approval()
        other_user = User.objects.create_user(
            username=unique_code("USER"),
            password=PASSWORD,
        )
        other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(),
            customer_code=unique_code("CUST"),
            full_name="Third Customer",
            customer_status="ACTIVE",
            created_at=timezone.now(),
        )
        CustomerProfile.objects.create(
            user=other_user,
            customer=other_customer,
        )
        other_token = Token.objects.create(user=other_user)

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")

        response = client.get(f"/api/approvals/{approval.approval_id}/")
        self.assertEqual(response.status_code, 404)


class AIToolApprovalTests(ApprovalTestBase):
    def test_transfer_tool_creates_pending_approval_without_moving_money(self):
        result = execute_tool(
            tool_name="transfer_money",
            raw_arguments=json.dumps(self._transfer_payload()),
            customer=self.customer,
        )

        self.assertEqual(result["status"], "pending_approval")
        approval = ApprovalRequest.objects.get(
            approval_id=result["approval_id"]
        )
        self.assertEqual(approval.status, ApprovalRequest.Status.PENDING)
        self.assertEqual(approval.risk_tier, "HIGH")

        self.account.refresh_from_db()
        self.assertEqual(self.account.balance, Decimal("1000.00"))

    def test_block_card_tool_accepts_a_label_fragment(self):
        card = BankCard.objects.create(
            card_id=uuid.uuid4(),
            account=self.account,
            card_last_four="4242",
            card_label="Travel card 0003",
            issued_at=timezone.now(),
        )

        result = execute_tool(
            tool_name="block_card",
            raw_arguments=json.dumps(
                {"card_last_four": "0003", "reason": "LOST"}
            ),
            customer=self.customer,
        )

        self.assertEqual(result["status"], "pending_approval")
        approval = ApprovalRequest.objects.get(
            approval_id=result["approval_id"]
        )
        self.assertEqual(approval.payload["card_id"], str(card.card_id))

    def test_block_card_tool_reports_unknown_card(self):
        with self.assertRaises(ToolInputError) as raised:
            execute_tool(
                tool_name="block_card",
                raw_arguments=json.dumps(
                    {"card_last_four": "9999", "reason": "LOST"}
                ),
                customer=self.customer,
            )

        self.assertIn("get_cards", str(raised.exception))


class ApprovalDeduplicationTests(ApprovalTestBase):
    def test_repeated_identical_request_reuses_the_pending_approval(self):
        first = self._approval()
        second = self._approval()

        self.assertEqual(first.approval_id, second.approval_id)
        self.assertEqual(
            ApprovalRequest.objects.filter(
                status=ApprovalRequest.Status.PENDING
            ).count(),
            1,
        )

    def test_different_payload_creates_a_separate_approval(self):
        first = self._approval()
        second = self._approval(
            payload=self._transfer_payload("200.00")
        )

        self.assertNotEqual(first.approval_id, second.approval_id)

    def test_new_approval_is_allowed_after_the_previous_one_is_denied(self):
        first = self._approval()
        services.deny(
            first.approval_id,
            customer=self.customer,
            user=self.user,
        )
        second = self._approval()

        self.assertNotEqual(first.approval_id, second.approval_id)
