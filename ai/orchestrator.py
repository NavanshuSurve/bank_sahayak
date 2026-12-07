
import json
import logging
import re
import time

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder

from .services import generate_response
from config.languages import HINGLISH_LABEL, LANGUAGE_LABELS

from .prompts import SYSTEM_PROMPT
from .exceptions import AIServiceError, ToolExecutionError, ToolInputError
from .tools.registry import TOOL_REGISTRY, get_tool_definitions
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


_HINGLISH_MARKERS = {
    "aapke", "batao", "chahiye", "dikha", "dikhao", "hai", "hain", "ka",
    "ke", "ki", "mere", "mera", "meri", "mujhe", "kaunsa",
}

# Language labels live in config.languages (shared with TTS/serializers).

def _has_devanagari(text):
    return any("\u0900" <= char <= "\u097f" for char in (text or ""))


# A write tool (which creates an approval) runs only when the customer
# explicitly asked for the action. Advice questions are excluded even
# when they contain an action word ("how do I block my card?").
_ADVICE_PATTERN = re.compile(
    r"\b(how (do|can|should|would) i|should i|what (should|do) i"
    r"|am i eligible|do i qualify|is it (safe|possible|ok|okay))\b",
    re.IGNORECASE,
)
_ACTION_PATTERN = re.compile(
    r"\b(apply|block|unblock|transfer|send|withdraw|create|submit"
    r"|raise|proceed|confirm|yes|yeah|ok|okay|sure|haan|karo|kardo"
    r"|bhejo|nikalo|kar do)\b",
    re.IGNORECASE,
)
_HINDI_ACTION_PATTERN = re.compile(
    r"(कर दो|करो|हाँ|ब्लॉक|आवेदन|भेजो|निकालो|बंद)"
)


def _has_write_consent(user_message):
    """True when the customer explicitly asked for a banking action."""
    text = user_message or ""
    if _ADVICE_PATTERN.search(text):
        return False
    return bool(
        _ACTION_PATTERN.search(text)
        or _HINDI_ACTION_PATTERN.search(text)
    )


def _resolve_response_language(user_message, language=None):
    """Return (code, label) for the language the reply should be in.

    Resolution order:
    1. An explicit "hinglish" preference (a human UI choice, never a
       Whisper code) always wins.
    2. An explicit supported Indian-language code ("hi", "mr", "bn", …)
       or a Whisper-detected code of the same set.
    3. Devanagari script without a specific code: Hindi (covers the
       common case where STT was forced to English but still produced
       Devanagari), and it overrides an "en" detected code.
    4. "auto"/missing: Roman Hinglish detection, then English.
    Unsupported codes fall back to English.
    """
    normalized = language.strip().lower() if isinstance(language, str) else ""

    if normalized == "hinglish":
        return "hinglish", HINGLISH_LABEL

    if normalized in LANGUAGE_LABELS and normalized != "en":
        return normalized, LANGUAGE_LABELS[normalized]

    if _has_devanagari(user_message):
        return "hi", LANGUAGE_LABELS["hi"]

    if normalized == "en":
        return "en", LANGUAGE_LABELS["en"]

    if normalized in ("", "auto"):
        words = re.findall(r"[a-z']+", (user_message or "").lower())
        if sum(word in _HINGLISH_MARKERS for word in words) >= 2:
            return "hinglish", HINGLISH_LABEL

    return "en", LANGUAGE_LABELS["en"]


def _interpret_tool_results(messages, language_label="English"):
    """Ask the model for a natural-language answer after tool results.

    Returns None when the model fails or still answers with JSON, so the
    caller can fall back to deterministic formatting.
    """
    interpretation_messages = list(messages)
    interpretation_messages.append({
        "role": "user",
        "content": (
            "Answer my previous question in 1-3 short, friendly, natural "
            f"sentences in {language_label} (the language of the "
            "customer's previous question) using the information above. "
            "Do not output JSON, code blocks, field names or raw tool data."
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


def run_chat(user_message, customer, language=None, history=None):
    """
    Manage the complete AI tool-calling lifecycle.
    Includes terminal timing diagnostics.

    ``language`` is the customer's spoken/preferred response language
    ("hi", "hinglish", "en", "auto" or None). The reply — including
    deterministic formatting — is produced in that language.

    ``history`` is the prior chat turns ({role, content}) supplied by the
    client. Only user/assistant text is accepted; tool payloads and approval
    secrets are never part of it.
    """

    total_start = time.perf_counter()

    print("\n" + "=" * 55, flush=True)
    print("BANK SAHAYAK AI REQUEST STARTED", flush=True)
    print("=" * 55, flush=True)

    response_language, response_language_label = _resolve_response_language(
        user_message, language
    )
    print(
        f"[INFO] Response language: {response_language} "
        f"({response_language_label})",
        flush=True,
    )

    system_prompt = SYSTEM_PROMPT + (
        "\n\nRESPONSE LANGUAGE (mandatory): Reply entirely in "
        f"{response_language_label}, the language of the customer's "
        "latest message. Use that language for the whole reply, including "
        "headings and field labels (translate labels such as Amount, "
        "Date and Status). Do not switch to English unless the customer "
        "message is in English."
    )

    messages = [
        {
            "role": "system",
            "content": system_prompt,
        },
    ]

    history_limit = getattr(settings, "AI_MAX_HISTORY_TURNS", 12)
    recent_turns = (
        (history or [])[-history_limit:]
        if history_limit > 0
        else []
    )
    for turn in recent_turns:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({
                "role": role,
                "content": content[:4000],
            })

    messages.append({
        "role": "user",
        "content": user_message,
    })

    print("[INFO] Customer message received", flush=True)

    tools = get_tool_definitions()

    print(f"[INFO] Registered tools: {len(tools)}", flush=True)

    total_tool_calls = 0
    tool_results = []
    approval_pending = False
    write_consent = _has_write_consent(user_message)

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

        # ASCII-escaped so non-Latin replies (e.g. Hindi) cannot crash
        # logging on consoles with a legacy encoding such as cp1252.
        print("[DEBUG] AI raw content:",
            repr(assistant_message.content).encode(
                "ascii", "backslashreplace"
            ).decode("ascii")
            if assistant_message.content
            else assistant_message.content,
            flush=True)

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
            # Only en/hi/hinglish have templates; for other Indian
            # languages the model's own reply (already instructed to be
            # in that language) is kept instead of an English template.
            for tool_result in tool_results:
                if tool_result["tool"] == "get_transactions" and response_language in (
                    "en",
                    "hi",
                    "hinglish",
                ):
                    transactions = tool_result["data"].get(
                        "transactions", []
                    )

                    reply = format_transactions(
                        transactions=transactions,
                        user_message=user_message,
                        language=response_language,
                    )

                    break

            # Some models echo the raw tool JSON or return nothing.
            # Ask the model to interpret the tool data once, then fall back
            # to deterministic formatting if that does not help.
            if tool_results and (not reply or _looks_like_json(reply)):
                interpreted = _interpret_tool_results(
                    messages, response_language_label
                )

                if interpreted:
                    reply = interpreted

            reply = format_json_reply(reply, language=response_language)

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
                "language": response_language,
            }

        # Enforce execution limits. If the model keeps requesting tools
        # past the limit (for example after a rejected call), make one
        # final no-tool attempt to explain the outcome to the customer
        # instead of failing the whole request.
        if (
            round_number >= settings.AI_MAX_TOOL_ROUNDS
            or total_tool_calls + len(tool_calls)
            > settings.AI_MAX_TOOL_CALLS
        ):
            reply = _interpret_tool_results(
                messages, response_language_label
            )

            if not reply:
                raise AIServiceError("Tool round limit exceeded.")

            reply = format_json_reply(
                reply, language=response_language
            )

            total_elapsed = time.perf_counter() - total_start

            print("\n" + "-" * 55, flush=True)
            print(
                f"[TIMING] TOTAL run_chat: {total_elapsed:.2f}s",
                flush=True,
            )
            print(
                "[INFO] Request completed with a limit fallback",
                flush=True,
            )
            print("=" * 55 + "\n", flush=True)

            return {
                "reply": reply,
                "tool_results": tool_results,
                "language": response_language,
            }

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

        # Execute each requested tool. Only one approval-creating write
        # is allowed per request: once one is pending, further write
        # calls are refused so the customer sees a single approval.
        for tool_call in tool_calls:

            total_tool_calls += 1

            tool_name = tool_call.function.name
            raw_arguments = tool_call.function.arguments

            print(
                f"\n[TOOL] Executing: {tool_name}",
                flush=True,
            )

            tool_start = time.perf_counter()

            is_write_tool = TOOL_REGISTRY.get(tool_name, {}).get("write")

            if is_write_tool and not write_consent:
                result = {
                    "error": (
                        "The customer has not explicitly requested this "
                        "action yet."
                    ),
                    "hint": (
                        "Do not create an approval. Explain the relevant "
                        "steps from the help guide and ask the customer "
                        "whether they want to proceed. Call the write "
                        "tool only after they agree."
                    ),
                }
                print(
                    f"[SKIP] Tool {tool_name}: waiting for customer "
                    "consent",
                    flush=True,
                )
            elif approval_pending and is_write_tool:
                result = {
                    "error": (
                        "An approval request is already pending for "
                        "this customer request."
                    ),
                    "hint": (
                        "Do not create another approval. Ask the "
                        "customer to confirm or deny the existing "
                        "approval first."
                    ),
                }
                print(
                    f"[SKIP] Tool {tool_name}: an approval is already "
                    "pending",
                    flush=True,
                )
            else:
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

                except ToolExecutionError as exc:

                    tool_elapsed = time.perf_counter() - tool_start

                    hint = (
                        str(exc)
                        if isinstance(exc, ToolInputError)
                        else ""
                    )

                    print(
                        f"[ERROR] Tool {tool_name} rejected "
                        f"after {tool_elapsed:.2f}s"
                        + (f": {hint}" if hint else ""),
                        flush=True,
                    )

                    logger.warning(
                        "AI tool execution rejected. Tool: %s", tool_name
                    )

                    result = {
                        "error": "Tool request rejected."
                    }
                    if isinstance(exc, ToolInputError):
                        result["hint"] = str(exc)

                if (
                    isinstance(result, dict)
                    and result.get("status") == "pending_approval"
                ):
                    approval_pending = True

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
