
import json
import logging
import time

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder

from .services import generate_response
from .prompts import SYSTEM_PROMPT
from .exceptions import AIServiceError, ToolExecutionError
from .tools.registry import get_tool_definitions
from .tools.executor import execute_tool
from .response_formatter import format_json_reply, format_transactions

logger = logging.getLogger(__name__)


def _looks_like_json(reply):
    """Return True when the reply is a raw JSON payload."""
    if not reply:
        return False
    stripped = reply.strip()
    if not stripped.startswith(("{", "[")):
        return False
    try:
        json.loads(stripped)
    except (json.JSONDecodeError, TypeError):
        return False
    return True


def _interpret_tool_results(messages):
    """Ask the model for a natural-language answer after tool results.

    Returns None when the model fails or still answers with JSON, so the
    caller can fall back to deterministic formatting.
    """
    interpretation_messages = list(messages)
    interpretation_messages.append({
        "role": "user",
        "content": (
            "Answer my previous question in 1-3 short, friendly, natural "
            "sentences using the information above. Do not output JSON, "
            "code blocks, field names or raw tool data."
        ),
    })

    try:
        response = generate_response(messages=interpretation_messages)
    except AIServiceError:
        return None

    if not response.choices:
        return None

    content = response.choices[0].message.content

    if not content or not content.strip() or _looks_like_json(content):
        return None

    return content.strip()


def run_chat(user_message, customer):
    """
    Manage the complete AI tool-calling lifecycle.
    Includes terminal timing diagnostics.
    """

    total_start = time.perf_counter()

    print("\n" + "=" * 55, flush=True)
    print("BANK SAHAYAK AI REQUEST STARTED", flush=True)
    print("=" * 55, flush=True)

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": user_message,
        },
    ]

    print("[INFO] Customer message received", flush=True)

    tools = get_tool_definitions()

    print(f"[INFO] Registered tools: {len(tools)}", flush=True)

    total_tool_calls = 0
    tool_results = []

    for round_number in range(
        settings.AI_MAX_TOOL_ROUNDS + 1
    ):

        print(
            f"\n[AI] Starting AI round {round_number + 1}",
            flush=True,
        )

        ai_start = time.perf_counter()

        response = generate_response(
            messages=messages,
            tools=tools,
        )

        ai_elapsed = time.perf_counter() - ai_start

        print(
            f"[TIMING] AI round {round_number + 1}: "
            f"{ai_elapsed:.2f} seconds",
            flush=True,
        )

        if not response.choices:
            raise AIServiceError("Invalid AI response.")

        assistant_message = response.choices[0].message
        
        print("\n[DEBUG] AI finish reason:",
      response.choices[0].finish_reason, flush=True)

        print("[DEBUG] AI raw content:",
            repr(assistant_message.content), flush=True)

        tool_calls = assistant_message.tool_calls or []

        print(
            f"[INFO] Tool calls requested: {len(tool_calls)}",
            flush=True,
        )

        # Print token usage if available
        usage = getattr(response, "usage", None)

        if usage:
            print(
                f"[TOKENS] Prompt: {usage.prompt_tokens}, "
                f"Completion: {usage.completion_tokens}",
                flush=True,
            )

        # If no tools are requested, return final reply.
        if not tool_calls:

            reply = assistant_message.content

            # Use deterministic formatting for transaction results.
            for tool_result in tool_results:
                if tool_result["tool"] == "get_transactions":
                    transactions = tool_result["data"].get(
                        "transactions", []
                    )

                    reply = format_transactions(
                        transactions=transactions,
                        user_message=user_message,
                    )

                    break

            # Some models echo the raw tool JSON or return nothing.
            # Ask the model to interpret the tool data once, then fall back
            # to deterministic formatting if that does not help.
            if tool_results and (not reply or _looks_like_json(reply)):
                interpreted = _interpret_tool_results(messages)

                if interpreted:
                    reply = interpreted

            reply = format_json_reply(reply)

            if not reply or not reply.strip():
                raise AIServiceError("Empty AI response.")

            total_elapsed = time.perf_counter() - total_start

            print("\n" + "-" * 55, flush=True)
            print(f"[TIMING] TOTAL run_chat: {total_elapsed:.2f}s",
                  flush=True)
            print("[INFO] Request completed successfully", flush=True)
            print("=" * 55 + "\n", flush=True)

            return {
                "reply": reply,
                "tool_results": tool_results,
            }

        # Enforce execution limits.
        if round_number >= settings.AI_MAX_TOOL_ROUNDS:
            raise AIServiceError("Tool round limit exceeded.")

        if (
            total_tool_calls + len(tool_calls)
            > settings.AI_MAX_TOOL_CALLS
        ):
            raise AIServiceError("Tool call limit exceeded.")

        # Preserve the assistant's tool request.
        messages.append({
            "role": "assistant",
            "content": assistant_message.content,
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in tool_calls
            ],
        })

        # Execute each requested tool.
        for tool_call in tool_calls:

            total_tool_calls += 1

            tool_name = tool_call.function.name
            raw_arguments = tool_call.function.arguments

            print(
                f"\n[TOOL] Executing: {tool_name}",
                flush=True,
            )

            tool_start = time.perf_counter()

            try:
                result = execute_tool(
                    tool_name=tool_name,
                    raw_arguments=raw_arguments,
                    customer=customer,
                )

                tool_elapsed = time.perf_counter() - tool_start

                print(
                    f"[TIMING] Tool {tool_name}: "
                    f"{tool_elapsed:.2f} seconds",
                    flush=True,
                )

                tool_results.append({
                    "tool": tool_name,
                    "data": result,
                })

            except ToolExecutionError:

                tool_elapsed = time.perf_counter() - tool_start

                print(
                    f"[ERROR] Tool {tool_name} rejected "
                    f"after {tool_elapsed:.2f}s",
                    flush=True,
                )

                logger.warning(
                    "AI tool execution rejected."
                )

                result = {
                    "error": "Tool request rejected."
                }

            # Return tool result to AI.
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(
                    result,
                    cls=DjangoJSONEncoder,
                ),
            })

    total_elapsed = time.perf_counter() - total_start

    print(
        f"\n[TIMING] TOTAL run_chat: {total_elapsed:.2f}s",
        flush=True,
    )

    raise AIServiceError(
        "Unable to complete AI request."
    )
