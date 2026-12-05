from django.conf import settings
from django.db import models
from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError


class Customers(models.Model):
    customer_id = models.UUIDField(primary_key=True)
    customer_code = models.CharField(max_length=20, unique=True)
    full_name = models.CharField(max_length=100)
    email = models.CharField(max_length=150, unique=True, blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    city = models.CharField(max_length=80, blank=True, null=True)
    customer_status = models.CharField(max_length=20)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "customers"

    def __str__(self):
        return self.full_name


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    customer = models.OneToOneField(
        Customers,
        on_delete=models.PROTECT,
        related_name="login_profile",
    )

    class Meta:
        db_table = "banking_customerprofile"

    def __str__(self):
        return f"{self.user.username} - {self.customer.customer_code}"


class IdempotencyRecord(models.Model):
    """Stores the first result for a client-supplied idempotency key."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="idempotency_records",
    )
    key = models.CharField(max_length=255)
    operation = models.CharField(max_length=32)
    # Nullable for non-destructive compatibility with records created before
    # request fingerprinting was introduced. Those records are fail-closed on
    # reuse because their original parameters cannot be reconstructed safely.
    request_fingerprint = models.CharField(max_length=64, null=True, blank=True)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    response_data = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "banking_idempotencyrecord"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key"],
                name="uniq_idempotency_user_key",
            )
        ]

    def __str__(self):
        return f"{self.user.username} - {self.key}"


CARD_REASONS = ("LOST", "STOLEN", "DAMAGED", "SUSPECTED_FRAUD", "OTHER")


def validate_non_blank(value):
    if not value or not value.strip():
        raise ValidationError("This value cannot be blank.")


class BankCard(models.Model):
    class CardType(models.TextChoices):
        DEBIT = "DEBIT", "Debit"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        BLOCKED = "BLOCKED", "Blocked"

    card_id = models.UUIDField(primary_key=True)
    account = models.ForeignKey(
        "banking.Accounts",
        on_delete=models.PROTECT,
        related_name="cards",
        db_column="account_id",
    )
    card_last_four = models.CharField(
        max_length=4,
        validators=[RegexValidator(r"^[0-9]{4}$", "Must contain exactly four ASCII digits.")],
    )
    card_label = models.CharField(max_length=80, validators=[validate_non_blank])
    card_type = models.CharField(max_length=12, choices=CardType.choices, default=CardType.DEBIT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    issued_at = models.DateTimeField()
    blocked_at = models.DateTimeField(null=True, blank=True)
    block_reason = models.CharField(max_length=32, choices=[(reason, reason) for reason in CARD_REASONS], null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account", "card_label"], name="uniq_card_account_label"),
            models.CheckConstraint(condition=~models.Q(card_label=""), name="card_label_not_empty"),
            models.CheckConstraint(condition=models.Q(card_type="DEBIT"), name="card_type_debit_only"),
            models.CheckConstraint(condition=models.Q(status="ACTIVE", blocked_at__isnull=True, block_reason__isnull=True) | models.Q(status="BLOCKED", blocked_at__isnull=False, block_reason__in=CARD_REASONS), name="card_status_metadata_valid"),
        ]
        indexes = [models.Index(fields=["account", "status"], name="card_account_status_idx")]

    def clean(self):
        validate_non_blank(self.card_label)
        if self.status == self.Status.ACTIVE and (self.blocked_at is not None or self.block_reason is not None):
            raise ValidationError("Active cards cannot have blocking metadata.")
        if self.status == self.Status.BLOCKED and (self.blocked_at is None or self.block_reason not in CARD_REASONS):
            raise ValidationError("Blocked cards require valid blocking metadata.")


class Beneficiary(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"

    beneficiary_id = models.UUIDField(primary_key=True)
    owner_customer = models.ForeignKey(
        "banking.Customers",
        on_delete=models.PROTECT,
        related_name="beneficiaries",
        db_column="customer_id",
    )
    destination_account = models.ForeignKey(
        "banking.Accounts",
        on_delete=models.PROTECT,
        related_name="beneficiaries",
        db_column="destination_account_id",
    )
    display_name = models.CharField(max_length=100, validators=[validate_non_blank])
    nickname = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner_customer", "destination_account"], name="uniq_beneficiary_owner_destination"),
            models.CheckConstraint(condition=~models.Q(display_name=""), name="beneficiary_display_name_not_empty"),
            models.CheckConstraint(condition=models.Q(status__in=["ACTIVE", "INACTIVE"]), name="beneficiary_status_valid"),
        ]
        indexes = [
            models.Index(fields=["owner_customer", "status"], name="beneficiary_owner_status_idx"),
            models.Index(fields=["owner_customer", "display_name"], name="beneficiary_owner_name_idx"),
        ]

    def clean(self):
        validate_non_blank(self.display_name)
        if self.nickname is not None:
            self.nickname = self.nickname.strip() or None
