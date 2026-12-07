import uuid
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .accounts.models import Accounts
from .beneficiaries.serializers import BeneficiarySerializer
from .models import BankCard, Beneficiary, CustomerProfile, Customers
from .transactions.models import Transactions


User = get_user_model()


class CardBeneficiaryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"F{uuid.uuid4().hex[:9].upper()}",
            full_name="Feature Customer", customer_status="ACTIVE", created_at=timezone.now(),
        )
        self.other_customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"F{uuid.uuid4().hex[:9].upper()}",
            full_name="Other Feature Customer", customer_status="ACTIVE", created_at=timezone.now(),
        )
        self.account = self._account(self.customer, "100.00", "ACTIVE")
        self.other_account = self._account(self.other_customer, "100.00", "ACTIVE")
        self.inactive_account = self._account(self.customer, "100.00", "INACTIVE")
        self.user = User.objects.create_user(username=f"feature_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
        CustomerProfile.objects.create(user=self.user, customer=self.customer)
        self.token = Token.objects.create(user=self.user)
        self.client.defaults["HTTP_X_BANKSAHAYAK_SERVICE_KEY"] = "test-only-bank-sahayak-service-key"
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {self.token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY="test-only-bank-sahayak-service-key",
        )
        self.card = BankCard.objects.create(
            card_id=uuid.uuid4(), account=self.account, card_last_four="1234",
            card_label="Primary", card_type="DEBIT", status="ACTIVE", issued_at=timezone.now(),
        )
        self.other_card = BankCard.objects.create(
            card_id=uuid.uuid4(), account=self.other_account, card_last_four="1234",
            card_label="Other", card_type="DEBIT", status="ACTIVE", issued_at=timezone.now(),
        )
        self.beneficiary = Beneficiary.objects.create(
            beneficiary_id=uuid.uuid4(), owner_customer=self.customer,
            destination_account=self.other_account, display_name="Rahul Verma", nickname="rahul", status="ACTIVE",
        )

    def _account(self, customer, balance, status):
        return Accounts.objects.create(
            account_id=uuid.uuid4(), account_number=f"F{uuid.uuid4().hex[:12].upper()}",
            customer=customer, account_type="SAVINGS", balance=balance, currency="INR",
            account_status=status, opened_at=timezone.now(),
        )

    def test_card_list_is_owned_paginated_and_masked(self):
        response = self.client.get("/api/cards/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["account_number_masked"], "****" + self.account.account_number[-4:])
        self.assertNotIn(self.account.account_number, str(response.data))
        self.assertNotIn("cvv", str(response.data).lower())

    def test_customer_without_cards_or_beneficiaries_gets_empty_lists(self):
        empty_customer = Customers.objects.create(
            customer_id=uuid.uuid4(), customer_code=f"F{uuid.uuid4().hex[:9].upper()}",
            full_name="Empty Feature Customer", customer_status="ACTIVE", created_at=timezone.now(),
        )
        empty_user = User.objects.create_user(username=f"empty_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
        CustomerProfile.objects.create(user=empty_user, customer=empty_customer)
        empty_token = Token.objects.create(user=empty_user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {empty_token.key}")
        self.assertEqual(self.client.get("/api/cards/me/").data["count"], 0)
        self.assertEqual(self.client.get("/api/beneficiaries/me/").data["count"], 0)

    def test_card_detail_cross_customer_and_authentication(self):
        invalid_identifier = self.client.get("/api/cards/not-a-uuid/")
        self.assertEqual(invalid_identifier.status_code, 404)
        self.assertEqual(self.client.get(f"/api/cards/{self.other_card.card_id}/").status_code, 404)
        self.client.credentials()
        self.assertIn(self.client.get(f"/api/cards/{self.card.card_id}/").status_code, {401, 403})
        self.client.credentials(HTTP_AUTHORIZATION="Token invalid-token")
        self.assertIn(self.client.get(f"/api/cards/{self.card.card_id}/").status_code, {401, 403})

    def test_card_block_is_idempotent_and_terminal(self):
        before_balance = Decimal(self.account.balance)
        first = self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "lost"}, format="json", HTTP_IDEMPOTENCY_KEY="card-key")
        second = self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "LOST"}, format="json", HTTP_IDEMPOTENCY_KEY="card-key")
        conflict = self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "STOLEN"}, format="json", HTTP_IDEMPOTENCY_KEY="card-key")
        blocked_again = self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "LOST"}, format="json", HTTP_IDEMPOTENCY_KEY="new-card-key")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data, second.data)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(blocked_again.status_code, 409)
        self.assertEqual(blocked_again.data["code"], "CARD_ALREADY_BLOCKED")
        self.card.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual(self.card.status, "BLOCKED")
        self.assertEqual(self.card.block_reason, "LOST")
        self.assertIsNotNone(self.card.blocked_at)
        self.assertEqual(self.account.balance, before_balance)
        self.assertEqual(Transactions.objects.count(), 0)

    def test_card_block_validation_and_rollback(self):
        missing = self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "LOST"}, format="json")
        invalid = self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "UNKNOWN"}, format="json", HTTP_IDEMPOTENCY_KEY="invalid")
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.data["code"], "VALIDATION_ERROR")
        with patch("banking.cards.services.BankCard.save", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                self.client.post(f"/api/cards/{self.card.card_id}/block/", {"reason": "DAMAGED"}, format="json", HTTP_IDEMPOTENCY_KEY="rollback")
        self.card.refresh_from_db()
        self.assertEqual(self.card.status, "ACTIVE")

    def test_card_unblock_restores_card_and_is_idempotent(self):
        blocked = self.client.post(
            f"/api/cards/{self.card.card_id}/block/",
            {"reason": "LOST"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="block-before-unblock",
        )
        self.assertEqual(blocked.status_code, 200)

        first = self.client.post(
            f"/api/cards/{self.card.card_id}/unblock/",
            format="json",
            HTTP_IDEMPOTENCY_KEY="unblock-key",
        )
        second = self.client.post(
            f"/api/cards/{self.card.card_id}/unblock/",
            format="json",
            HTTP_IDEMPOTENCY_KEY="unblock-key",
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data, second.data)

        self.card.refresh_from_db()
        self.assertEqual(self.card.status, "ACTIVE")
        self.assertIsNone(self.card.blocked_at)
        self.assertIsNone(self.card.block_reason)

        already_active = self.client.post(
            f"/api/cards/{self.card.card_id}/unblock/",
            format="json",
            HTTP_IDEMPOTENCY_KEY="new-unblock-key",
        )
        self.assertEqual(already_active.status_code, 409)
        self.assertEqual(already_active.data["code"], "CARD_ALREADY_ACTIVE")

    def test_card_unblock_requires_ownership_and_idempotency(self):
        self.card.status = "BLOCKED"
        self.card.blocked_at = timezone.now()
        self.card.block_reason = "STOLEN"
        self.card.save()

        cross_customer = self.client.post(
            f"/api/cards/{self.other_card.card_id}/unblock/",
            format="json",
            HTTP_IDEMPOTENCY_KEY="cross-customer",
        )
        self.assertEqual(cross_customer.status_code, 404)

        missing_key = self.client.post(
            f"/api/cards/{self.card.card_id}/unblock/",
            format="json",
        )
        self.assertEqual(missing_key.status_code, 400)

        malformed = self.client.post(
            "/api/cards/not-a-uuid/unblock/",
            format="json",
            HTTP_IDEMPOTENCY_KEY="malformed",
        )
        self.assertEqual(malformed.status_code, 404)

    def test_card_unblock_rolls_back_on_failure(self):
        self.card.status = "BLOCKED"
        self.card.blocked_at = timezone.now()
        self.card.block_reason = "DAMAGED"
        self.card.save()

        with patch("banking.cards.services.BankCard.save", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    f"/api/cards/{self.card.card_id}/unblock/",
                    format="json",
                    HTTP_IDEMPOTENCY_KEY="unblock-rollback",
                )

        self.card.refresh_from_db()
        self.assertEqual(self.card.status, "BLOCKED")
        self.assertEqual(self.card.block_reason, "DAMAGED")

    def test_card_model_rejects_invalid_fields(self):
        invalid = BankCard(
            card_id=uuid.uuid4(), account=self.account, card_last_four="12x4",
            card_label="   ", card_type="CREDIT", status="ACTIVE", issued_at=timezone.now(),
        )
        with self.assertRaises(ValidationError):
            invalid.full_clean()

    def test_beneficiary_search_resolution_and_ambiguity(self):
        duplicate = Beneficiary.objects.create(
            beneficiary_id=uuid.uuid4(), owner_customer=self.customer,
            destination_account=self.account, display_name="RAHUL VERMA", nickname="home", status="ACTIVE",
        )
        response = self.client.get("/api/beneficiaries/me/?search=rahul")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertTrue(all(row["usable"] for row in response.data["results"]))
        self.assertTrue(all(row["account_number_masked"] != self.other_account.account_number for row in response.data["results"]))
        resolved = self.client.get(f"/api/beneficiaries/{self.beneficiary.beneficiary_id}/resolve/")
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(resolved.data["destination_account_number"], self.other_account.account_number)
        self.assertEqual(resolved["Cache-Control"], "no-store")

    def test_beneficiary_inactive_and_cross_customer_resolution(self):
        inactive = Beneficiary.objects.create(
            beneficiary_id=uuid.uuid4(), owner_customer=self.customer,
            destination_account=self.inactive_account, display_name="Inactive", nickname="inactive", status="ACTIVE",
        )
        response = self.client.get(f"/api/beneficiaries/{inactive.beneficiary_id}/resolve/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["usable"])
        self.assertEqual(response.data["reason"], "DESTINATION_ACCOUNT_INACTIVE")
        self.assertIsNone(response.data["destination_account_number"])
        other_beneficiary = Beneficiary.objects.create(
            beneficiary_id=uuid.uuid4(), owner_customer=self.other_customer,
            destination_account=self.account, display_name="Private", status="ACTIVE",
        )
        self.assertEqual(self.client.get(f"/api/beneficiaries/{other_beneficiary.beneficiary_id}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/beneficiaries/{other_beneficiary.beneficiary_id}/resolve/").status_code, 404)

    def test_beneficiary_unknown_query_is_rejected_and_lookup_has_no_financial_effect(self):
        response = self.client.get("/api/beneficiaries/me/?unexpected=x")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "VALIDATION_ERROR")
        before = Decimal(self.account.balance), Transactions.objects.count()
        self.client.get(f"/api/beneficiaries/{self.beneficiary.beneficiary_id}/")
        self.assertEqual((self.account.refresh_from_db() or self.account.balance, Transactions.objects.count()), before)
