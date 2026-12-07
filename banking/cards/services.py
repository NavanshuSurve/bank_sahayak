from django.db import transaction
from django.utils import timezone

from banking.models import BankCard
from banking.services import OperationError


class CardAlreadyBlocked(OperationError):
    status_code = 409

    @property
    def code(self):
        return "CARD_ALREADY_BLOCKED"


class CardAlreadyActive(OperationError):
    status_code = 409

    @property
    def code(self):
        return "CARD_ALREADY_ACTIVE"


def _locked_owned_card(card_id, customer):
    card = (
        BankCard.objects.select_for_update()
        .select_related("account", "account__customer")
        .filter(card_id=card_id, account__customer=customer)
        .first()
    )
    if card is None:
        raise OperationError("Not found.", 404)
    return card


@transaction.atomic
def block_card(card_id, customer, reason):
    card = _locked_owned_card(card_id, customer)
    if card.status == BankCard.Status.BLOCKED:
        raise CardAlreadyBlocked("Card is already blocked.")
    card.status = BankCard.Status.BLOCKED
    card.blocked_at = timezone.now()
    card.block_reason = reason
    card.save(update_fields=["status", "blocked_at", "block_reason", "updated_at"])
    return card


@transaction.atomic
def unblock_card(card_id, customer):
    card = _locked_owned_card(card_id, customer)
    if card.status == BankCard.Status.ACTIVE:
        raise CardAlreadyActive("Card is already active.")
    card.status = BankCard.Status.ACTIVE
    card.blocked_at = None
    card.block_reason = None
    card.save(update_fields=["status", "blocked_at", "block_reason", "updated_at"])
    return card
