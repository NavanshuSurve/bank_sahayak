from .accounts import (
    GET_ACCOUNTS_DEFINITION,
    GetAccountsArguments,
    get_accounts,
)
from .beneficiaries import (
    GET_BENEFICIARIES_DEFINITION,
    GetBeneficiariesArguments,
    get_beneficiaries,
)
from .cards import (
    GET_CARDS_DEFINITION,
    GetCardsArguments,
    get_cards,
)
from .help_guide import (
    RETRIEVE_HELP_DEFINITION,
    RetrieveHelpArguments,
    retrieve_help,
)
from .loans import (
    GET_LOANS_DEFINITION,
    GetLoansArguments,
    get_loans,
)
from .service_requests import (
    GET_SERVICE_REQUESTS_DEFINITION,
    GetServiceRequestsArguments,
    get_service_requests,
)
from .transactions import (
    GET_TRANSACTIONS_DEFINITION,
    GET_TRANSACTION_DETAILS_DEFINITION,
    GetTransactionDetailsArguments,
    GetTransactionsArguments,
    get_transaction_details,
    get_transactions,
)
from .write_operations import (
    BLOCK_CARD_DEFINITION,
    CREATE_LOAN_REQUEST_DEFINITION,
    CREATE_SERVICE_REQUEST_DEFINITION,
    TRANSFER_MONEY_DEFINITION,
    UNBLOCK_CARD_DEFINITION,
    WITHDRAW_MONEY_DEFINITION,
    BlockCardArguments,
    CreateLoanRequestArguments,
    CreateServiceRequestArguments,
    TransferMoneyArguments,
    UnblockCardArguments,
    WithdrawMoneyArguments,
    block_card,
    create_loan_request,
    create_service_request,
    transfer_money,
    unblock_card,
    withdraw_money,
)


TOOL_REGISTRY = {
    "get_accounts": {
        "definition": GET_ACCOUNTS_DEFINITION,
        "handler": get_accounts,
        "serializer": GetAccountsArguments,
    },
    "get_cards": {
        "definition": GET_CARDS_DEFINITION,
        "handler": get_cards,
        "serializer": GetCardsArguments,
    },
    "get_beneficiaries": {
        "definition": GET_BENEFICIARIES_DEFINITION,
        "handler": get_beneficiaries,
        "serializer": GetBeneficiariesArguments,
    },
    "get_loans": {
        "definition": GET_LOANS_DEFINITION,
        "handler": get_loans,
        "serializer": GetLoansArguments,
    },
    "get_service_requests": {
        "definition": GET_SERVICE_REQUESTS_DEFINITION,
        "handler": get_service_requests,
        "serializer": GetServiceRequestsArguments,
    },
    "get_transactions": {
        "definition": GET_TRANSACTIONS_DEFINITION,
        "handler": get_transactions,
        "serializer": GetTransactionsArguments,
    },
    "get_transaction_details": {
        "definition": GET_TRANSACTION_DETAILS_DEFINITION,
        "handler": get_transaction_details,
        "serializer": GetTransactionDetailsArguments,
    },
    "transfer_money": {
        "definition": TRANSFER_MONEY_DEFINITION,
        "handler": transfer_money,
        "serializer": TransferMoneyArguments,
        "write": True,
    },
    "withdraw_money": {
        "definition": WITHDRAW_MONEY_DEFINITION,
        "handler": withdraw_money,
        "serializer": WithdrawMoneyArguments,
        "write": True,
    },
    "block_card": {
        "definition": BLOCK_CARD_DEFINITION,
        "handler": block_card,
        "serializer": BlockCardArguments,
        "write": True,
    },
    "unblock_card": {
        "definition": UNBLOCK_CARD_DEFINITION,
        "handler": unblock_card,
        "serializer": UnblockCardArguments,
        "write": True,
    },
    "create_loan_request": {
        "definition": CREATE_LOAN_REQUEST_DEFINITION,
        "handler": create_loan_request,
        "serializer": CreateLoanRequestArguments,
        "write": True,
    },
    "create_service_request": {
        "definition": CREATE_SERVICE_REQUEST_DEFINITION,
        "handler": create_service_request,
        "serializer": CreateServiceRequestArguments,
        "write": True,
    },
    "retrieve_help": {
        "definition": RETRIEVE_HELP_DEFINITION,
        "handler": retrieve_help,
        "serializer": RetrieveHelpArguments,
    },
}


def get_tool_definitions():
    return [
        tool["definition"]
        for tool in TOOL_REGISTRY.values()
    ]
