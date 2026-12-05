from django.db import transaction
from django.utils import timezone

from banking.models import BankCard
from banking.services import OperationError


class CardAlreadyBlocked(OperationError):
    status_code = 409

    @property
    def code(self):
        return "CARD_ALREADY_BLOCKED"


@transaction.atomic
def block_card(card_id, customer, reason):
    card = (
        BankCard.objects.select_for_update()
        .select_related("account", "account__customer")
        .filter(card_id=card_id, account__customer=customer)
        .first()
    )
    if card is None:
        raise OperationError("Not found.", 404)
    if card.status == BankCard.Status.BLOCKED:
        raise CardAlreadyBlocked("Card is already blocked.")
    card.status = BankCard.Status.BLOCKED
    card.blocked_at = timezone.now()
    card.block_reason = reason
    card.save(update_fields=["status", "blocked_at", "block_reason", "updated_at"])
    return card
