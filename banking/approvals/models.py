"""Persistent state for human-approved banking operations.

An ``ApprovalRequest`` is the capability the AI receives: the model may only
reference its identifier. Verification secrets (password, OTP) are never
stored on it; only a salted OTP hash is kept, and it is cleared after use.
"""

import uuid

from django.conf import settings
from django.db import models


class ApprovalRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        DENIED = "DENIED", "Denied"
        EXPIRED = "EXPIRED", "Expired"
        EXECUTED = "EXECUTED", "Executed"
        FAILED = "FAILED", "Failed"

    class RiskTier(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    approval_id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="approval_requests",
    )
    customer = models.ForeignKey(
        "banking.Customers",
        on_delete=models.CASCADE,
        related_name="approval_requests",
        db_column="customer_id",
    )
    operation = models.CharField(max_length=40)
    risk_tier = models.CharField(
        max_length=8,
        choices=RiskTier.choices,
    )
    channel = models.CharField(max_length=16, default="chat")
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )

    # Verification state. Secrets are never stored: the OTP is salted and
    # hashed, then cleared as soon as it is used.
    otp_hash = models.CharField(max_length=128, null=True, blank=True)
    otp_expires_at = models.DateTimeField(null=True, blank=True)
    otp_sent_count = models.PositiveSmallIntegerField(default=0)
    otp_attempts = models.PositiveSmallIntegerField(default=0)
    auth_attempts = models.PositiveSmallIntegerField(default=0)

    approved_at = models.DateTimeField(null=True, blank=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    # Authoritative result of the executed operation, replayed verbatim on
    # retries so an approval can never move money twice.
    result_status = models.PositiveSmallIntegerField(null=True, blank=True)
    result_data = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "banking_approvalrequest"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "status"],
                name="approval_user_status_idx",
            ),
            models.Index(
                fields=["customer", "created_at"],
                name="approval_customer_created_idx",
            ),
        ]

    def __str__(self):
        return f"{self.operation} ({self.status})"


class ApprovalEvent(models.Model):
    """Audit trail for an approval. Never stores secrets."""

    class Type(models.TextChoices):
        CREATED = "CREATED", "Created"
        OTP_REQUESTED = "OTP_REQUESTED", "OTP requested"
        AUTH_FAILED = "AUTH_FAILED", "Authentication failed"
        APPROVED = "APPROVED", "Approved"
        DENIED = "DENIED", "Denied"
        EXPIRED = "EXPIRED", "Expired"
        EXECUTED = "EXECUTED", "Executed"
        FAILED = "FAILED", "Failed"

    approval = models.ForeignKey(
        ApprovalRequest,
        on_delete=models.CASCADE,
        related_name="events",
    )
    event_type = models.CharField(max_length=20, choices=Type.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approval_events",
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "banking_approvalevent"
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.approval_id} - {self.event_type}"
