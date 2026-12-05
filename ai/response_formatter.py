
def format_transactions(transactions, user_message):
    """Format transaction records into a conversational response."""

    is_hindi = any(
        "\u0900" <= char <= "\u097F"
        for char in user_message
    )

    if not transactions:
        if is_hindi:
            return "आपके अनुरोध के अनुसार कोई ट्रांजैक्शन नहीं मिला।"
        return "No matching transactions were found."

    if is_hindi:
        labels = {
            "TRANSFER_IN": "पैसे प्राप्त हुए",
            "TRANSFER_OUT": "पैसे भेजे गए",
            "WITHDRAWAL": "नकद निकासी",
            "DEPOSIT": "पैसे जमा किए गए",
        }

        statuses = {
            "SUCCESS": "सफल",
            "FAILED": "असफल",
            "PENDING": "लंबित",
        }

        lines = [
            f"आपके {len(transactions)} ट्रांजैक्शन मिल गए हैं:"
        ]

    else:
        labels = {
            "TRANSFER_IN": "Money received",
            "TRANSFER_OUT": "Money sent",
            "WITHDRAWAL": "Cash withdrawal",
            "DEPOSIT": "Deposit",
        }

        statuses = {
            "SUCCESS": "Successful",
            "FAILED": "Failed",
            "PENDING": "Pending",
        }

        lines = [
            f"I found {len(transactions)} transactions:"
        ]

    for index, transaction in enumerate(transactions, start=1):
        transaction_type = transaction.get("transaction_type", "UNKNOWN")
        status = transaction.get("transaction_status", "UNKNOWN")
        amount = transaction.get("amount", "N/A")
        occurred_at = transaction.get("occurred_at", "")

        date = occurred_at[:10] if occurred_at else "N/A"

        transaction_label = labels.get(
            transaction_type, transaction_type
        )

        status_label = statuses.get(status, status)

        lines.append(
            f"{index}. {transaction_label}\n"
            f"   Amount: ₹{amount}\n"
            f"   Date: {date}\n"
            f"   Status: {status_label}"
        )

    return "\n\n".join(lines)
