import json


def _render_value(value):
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if item is None or item == "" or item == []:
                continue
            label = str(key).replace("_", " ")
            parts.append(f"{label}: {_render_value(item)}")
        return ", ".join(parts)
    if isinstance(value, (list, tuple)):
        return "; ".join(_render_value(item) for item in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _render_payload(payload):
    lines = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            title = str(key).replace("_", " ").capitalize()
            if isinstance(value, list):
                if value:
                    lines.append(f"{title}:")
                    for index, item in enumerate(value, start=1):
                        lines.append(f"{index}. {_render_value(item)}")
                else:
                    lines.append(f"{title}: none on record.")
            elif value not in (None, ""):
                lines.append(f"{title}: {_render_value(value)}")
    elif isinstance(payload, list):
        if payload:
            lines.extend(
                f"{index}. {_render_value(item)}"
                for index, item in enumerate(payload, start=1)
            )
        else:
            lines.append("No records found.")
    return "\n".join(lines)


def format_json_reply(reply):
    """Turn a raw JSON tool echo into readable text.

    Some local models answer with the tool result verbatim instead of a
    conversational sentence. Non-JSON replies are returned unchanged.
    """
    if not reply:
        return reply
    stripped = reply.strip()
    if not stripped.startswith(("{", "[")):
        return reply
    try:
        parsed = json.loads(stripped)
    except (json.JSONDecodeError, TypeError):
        return reply
    if not isinstance(parsed, (dict, list)):
        return reply
    rendered = _render_payload(parsed)
    return rendered or reply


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
