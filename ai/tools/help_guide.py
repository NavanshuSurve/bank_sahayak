"""Retrieval tool for the customer help guide."""

from rest_framework import serializers

from ai.knowledge.exceptions import HelpRetrievalError
from ai.knowledge.retriever import search_help


RETRIEVE_HELP_DEFINITION = {
    "type": "function",
    "function": {
        "name": "retrieve_help",
        "description": (
            "Search the Bank Sahayak help guide for the instructions "
            "that match a customer's question. Use this for how-to and "
            "what-should-I-do questions about supported banking tasks "
            "such as a lost card, transfers, withdrawals, loans, "
            "service requests, approvals or OTPs. Returns the most "
            "relevant help sections with their instructions."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Short search text built from the customer's "
                        "question, for example 'lost card block' or "
                        "'home loan eligibility'."
                    ),
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}


class RetrieveHelpArguments(serializers.Serializer):
    query = serializers.CharField(max_length=500)


def retrieve_help(customer, query):
    """Return the most relevant help-guide chunks for a query.

    ``customer`` is accepted for the shared tool-handler signature, but
    the help guide is public knowledge and is not customer-scoped.
    """
    try:
        matches = search_help(query)
    except HelpRetrievalError as exc:
        return {
            "query": query,
            "matches": [],
            "error": str(exc),
        }

    return {
        "query": query,
        "matches": [
            {
                "section": match["section"],
                "title": match["title"],
                "instructions": match["content"],
                "relevance": round(match["score"], 4),
            }
            for match in matches
        ],
    }
