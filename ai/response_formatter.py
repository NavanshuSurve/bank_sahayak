
import json


def _has_devanagari(text):
    return any("\u0900" <= char <= "\u097f" for char in (text or ""))


_TEMPLATES = {
    "en": {
        "header": "I found {count} transactions:",
        "empty": "No matching transactions were found.",
        "labels": {
            "TRANSFER_IN": "Money received",
            "TRANSFER_OUT": "Money sent",
            "WITHDRAWAL": "Cash withdrawal",
            "DEPOSIT": "Deposit",
        },
        "statuses": {
            "SUCCESS": "Successful",
            "FAILED": "Failed",
            "PENDING": "Pending",
        },
        "fields": ("Amount", "Date", "Status"),
        "yes": "yes",
        "no": "no",
        "none_on_record": "none on record.",
        "no_records": "No records found.",
    },
    "hi": {
        "header": "आपके {count} ट्रांजैक्शन मिल गए हैं:",
        "empty": "आपके अनुरोध के अनुसार कोई ट्रांजैक्शन नहीं मिला।",
        "labels": {
            "TRANSFER_IN": "पैसे प्राप्त हुए",
            "TRANSFER_OUT": "पैसे भेजे गए",
            "WITHDRAWAL": "नकद निकासी",
            "DEPOSIT": "पैसे जमा किए गए",
        },
        "statuses": {
            "SUCCESS": "सफल",
            "FAILED": "असफल",
            "PENDING": "लंबित",
        },
        "fields": ("राशि", "तारीख", "स्थिति"),
        "yes": "हाँ",
        "no": "नहीं",
        "none_on_record": "कोई रिकॉर्ड नहीं।",
        "no_records": "कोई रिकॉर्ड नहीं मिला।",
    },
    "hinglish": {
        "header": "Aapke {count} transactions mil gaye hain:",
        "empty": "Koi matching transaction nahi mila.",
        "labels": {
            "TRANSFER_IN": "Paise mile",
            "TRANSFER_OUT": "Paise bheje gaye",
            "WITHDRAWAL": "Cash nikala gaya",
            "DEPOSIT": "Paise jama hue",
        },
        "statuses": {
            "SUCCESS": "Safal",
            "FAILED": "Asafal",
            "PENDING": "Lambit",
        },
        "fields": ("Amount", "Date", "Status"),
        "yes": "haan",
        "no": "nahi",
        "none_on_record": "koi record nahi hai.",
        "no_records": "Koi record nahi mila.",
    },
}


def _template(language):
    return _TEMPLATES.get(language) or _TEMPLATES["en"]


def _render_value(value, language="en"):
    template = _template(language)
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if item is None or item == "" or item == []:
                continue
            label = str(key).replace("_", " ")
            parts.append(f"{label}: {_render_value(item, language)}")
        return ", ".join(parts)
    if isinstance(value, (list, tuple)):
        return "; ".join(_render_value(item, language) for item in value)
    if isinstance(value, bool):
        return template["yes"] if value else template["no"]
    return str(value)


def _render_payload(payload, language="en"):
    template = _template(language)
    lines = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            title = str(key).replace("_", " ").capitalize()
            if isinstance(value, list):
                if value:
                    lines.append(f"{title}:")
                    for index, item in enumerate(value, start=1):
                        lines.append(f"{index}. {_render_value(item, language)}")
                else:
                    lines.append(f"{title}: {template['none_on_record']}")
            elif value not in (None, ""):
                lines.append(f"{title}: {_render_value(value, language)}")
    elif isinstance(payload, list):
        if payload:
            lines.extend(
                f"{index}. {_render_value(item, language)}"
                for index, item in enumerate(payload, start=1)
            )
        else:
            lines.append(template["no_records"])
    return "\n".join(lines)


def format_json_reply(reply, language=None):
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
    rendered = _render_payload(parsed, language if language in _TEMPLATES else "en")
    return rendered or reply


def format_transactions(transactions, user_message, language=None):
    """Format transaction records into a conversational response.

    ``language`` is the resolved response language ("hi", "hinglish" or
    "en"). When it is not given, Hindi is detected from Devanagari script
    in the user message (the previous behaviour).
    """
    if language in _TEMPLATES:
        code = language
    elif _has_devanagari(user_message):
        code = "hi"
    else:
        code = "en"

    template = _TEMPLATES[code]

    if not transactions:
        return template["empty"]

    amount_label, date_label, status_label = template["fields"]
    lines = [template["header"].format(count=len(transactions))]

    for index, transaction in enumerate(transactions, start=1):
        transaction_type = transaction.get("transaction_type", "UNKNOWN")
        status = transaction.get("transaction_status", "UNKNOWN")
        amount = transaction.get("amount", "N/A")
        occurred_at = transaction.get("occurred_at", "")

        date = occurred_at[:10] if occurred_at else "N/A"

        transaction_label = template["labels"].get(
            transaction_type, transaction_type
        )
        status_text = template["statuses"].get(status, status)

        lines.append(
            f"{index}. {transaction_label}\n"
            f"   {amount_label}: ₹{amount}\n"
            f"   {date_label}: {date}\n"
            f"   {status_label}: {status_text}"
        )

    return "\n\n".join(lines)
