"""Help-guide retrieval (RAG) for the Bank Sahayak assistant.

The customer help guide in ``docs/HELP_GUIDE.txt`` is chunked, embedded
and stored in a small SQLite vector store. The ``retrieve_help`` AI tool
searches that store during a conversation and returns the most relevant
instructions.
"""
