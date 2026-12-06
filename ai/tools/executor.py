import json
import logging

from ai.exceptions import ToolInputError

from .registry import TOOL_REGISTRY


logger = logging.getLogger(__name__)


def execute_tool(tool_name, raw_arguments, customer):

    # 1. Verify customer identity is available.
    if customer is None:
        raise ToolExecutionError(
            "Customer authorization required."
        )

    # 2. Verify the tool is allowed.
    if tool_name not in TOOL_REGISTRY:
        logger.warning("Unregistered AI tool rejected.")

        raise ToolExecutionError(
            "Requested tool is not permitted."
        )

    tool = TOOL_REGISTRY[tool_name]

    # 3. Parse arguments safely.
    try:
        arguments = json.loads(raw_arguments)

    except (json.JSONDecodeError, TypeError):
        raise ToolExecutionError(
            "Invalid tool arguments."
        )

    if not isinstance(arguments, dict):
        raise ToolExecutionError(
            "Tool arguments must be an object."
        )

    # 4. Reject unexpected arguments.
    serializer = tool["serializer"](data=arguments)

    unknown_fields = (
        set(arguments) - set(serializer.fields)
    )

    if unknown_fields:
        raise ToolInputError(
            "Unexpected arguments: "
            + ", ".join(sorted(unknown_fields))
            + "."
        )

    # 5. Validate permitted arguments.
    if not serializer.is_valid():
        raise ToolInputError(
            "Invalid or missing fields: "
            + ", ".join(sorted(serializer.errors))
            + "."
        )

    # 6. Execute with server-controlled identity.
    return tool["handler"](
        customer=customer,
        **serializer.validated_data,
    )