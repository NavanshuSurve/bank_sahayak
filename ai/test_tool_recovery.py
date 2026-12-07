from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from ai.exceptions import AIServiceError, ToolExecutionError, ToolInputError
from ai.orchestrator import _has_write_consent, run_chat
from ai.tools.write_operations import block_card, unblock_card
from banking.models import BankCard


def _tool_call(name="block_card", arguments="{}", call_id="call_1"):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def _tool_call_response(*calls):
    if not calls:
        calls = (_tool_call(),)
    message = SimpleNamespace(content=None, tool_calls=list(calls))
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=message,
                finish_reason="tool_calls",
            )
        ],
        usage=None,
    )


def _text_response(text):
    message = SimpleNamespace(content=text, tool_calls=None)
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=message,
                finish_reason="stop",
            )
        ],
        usage=None,
    )


class CardToolGuardTests(SimpleTestCase):
    @patch("ai.tools.write_operations._match_card")
    def test_block_card_points_to_unblock_when_already_blocked(
        self, match_card
    ):
        match_card.return_value = SimpleNamespace(
            status=BankCard.Status.BLOCKED,
            card_label="Savings debit",
            card_last_four="0001",
        )

        with self.assertRaises(ToolInputError) as caught:
            block_card(
                customer=object(),
                card_last_four="0001",
                reason="LOST",
            )

        self.assertIn("unblock", str(caught.exception))

    @patch("ai.tools.write_operations._match_card")
    def test_unblock_card_explains_an_active_card(self, match_card):
        match_card.return_value = SimpleNamespace(
            status=BankCard.Status.ACTIVE,
            card_label="Savings debit",
            card_last_four="0001",
        )

        with self.assertRaises(ToolInputError) as caught:
            unblock_card(customer=object(), card_last_four="0001")

        self.assertIn("already active", str(caught.exception))


    @patch("ai.tools.write_operations._create")
    @patch("ai.tools.write_operations._match_card")
    def test_block_card_still_proceeds_for_an_active_card(
        self, match_card, create
    ):
        match_card.return_value = SimpleNamespace(
            status=BankCard.Status.ACTIVE,
            card_label="Savings debit",
            card_last_four="0001",
            card_id="card-1",
        )
        create.return_value = {"status": "pending_approval"}

        result = block_card(
            customer=object(),
            card_last_four="0001",
            reason="LOST",
        )

        self.assertEqual(result["status"], "pending_approval")
        create.assert_called_once()

    @patch("ai.tools.write_operations._create")
    @patch("ai.tools.write_operations._match_card")
    def test_unblock_card_still_proceeds_for_a_blocked_card(
        self, match_card, create
    ):
        match_card.return_value = SimpleNamespace(
            status=BankCard.Status.BLOCKED,
            card_label="Savings debit",
            card_last_four="0001",
            block_reason="LOST",
            card_id="card-1",
        )
        create.return_value = {"status": "pending_approval"}

        result = unblock_card(customer=object(), card_last_four="0001")

        self.assertEqual(result["status"], "pending_approval")
        create.assert_called_once()


class WriteConsentTests(SimpleTestCase):
    def test_informational_questions_do_not_authorize_writes(self):
        for message in (
            "how do i qualify for a loan??",
            "what should i do if my card is lost?",
            "should i block my card?",
            "how do i transfer money?",
        ):
            self.assertFalse(_has_write_consent(message), message)

    def test_explicit_requests_authorize_writes(self):
        for message in (
            "apply for a home loan",
            "block my card ending 4242",
            "transfer 500 to SB100002",
            "yes, please do it",
            "haan kar do",
        ):
            self.assertTrue(_has_write_consent(message), message)


class ToolRoundFallbackTests(SimpleTestCase):
    @patch("ai.orchestrator.execute_tool")
    @patch("ai.orchestrator.generate_response")
    def test_run_chat_skips_a_write_without_customer_consent(
        self,
        generate_response,
        execute_tool,
    ):
        generate_response.side_effect = [
            _tool_call_response(
                _tool_call(name="create_loan_request")
            ),
            _text_response("Here is how you can qualify for a loan."),
        ]

        result = run_chat(
            "how do i qualify for a loan?",
            customer=object(),
        )

        execute_tool.assert_not_called()
        self.assertEqual(
            result["reply"],
            "Here is how you can qualify for a loan.",
        )

    @patch("ai.orchestrator.execute_tool")
    @patch("ai.orchestrator.generate_response")
    def test_run_chat_allows_a_write_the_customer_asked_for(
        self,
        generate_response,
        execute_tool,
    ):
        generate_response.side_effect = [
            _tool_call_response(
                _tool_call(name="create_loan_request")
            ),
            _text_response("Your loan request is ready for approval."),
        ]
        execute_tool.return_value = {
            "status": "pending_approval",
            "approval_id": "approval-1",
        }

        run_chat(
            "apply for a personal loan of 50000 for 24 months",
            customer=object(),
        )

        self.assertEqual(execute_tool.call_count, 1)

    @patch("ai.orchestrator.execute_tool")
    @patch("ai.orchestrator.generate_response")
    def test_run_chat_creates_at_most_one_approval_per_request(
        self,
        generate_response,
        execute_tool,
    ):
        generate_response.side_effect = [
            _tool_call_response(
                _tool_call(call_id="call_1"),
                _tool_call(call_id="call_2"),
            ),
            _text_response("Please confirm the approval."),
        ]
        execute_tool.return_value = {
            "status": "pending_approval",
            "approval_id": "approval-1",
        }

        result = run_chat("block my card", customer=object())

        self.assertEqual(execute_tool.call_count, 1)
        self.assertEqual(result["reply"], "Please confirm the approval.")

    @patch("ai.orchestrator._interpret_tool_results")
    @patch("ai.orchestrator.execute_tool")
    @patch("ai.orchestrator.generate_response")
    def test_run_chat_explains_instead_of_failing_at_the_round_limit(
        self,
        generate_response,
        execute_tool,
        interpret_tool_results,
    ):
        generate_response.return_value = _tool_call_response()
        execute_tool.side_effect = ToolExecutionError("rejected")
        interpret_tool_results.return_value = (
            "That card is already blocked. I can unblock it instead."
        )

        result = run_chat("my card is lost", customer=object())

        self.assertIn("already blocked", result["reply"])
        interpret_tool_results.assert_called_once()

    @patch("ai.orchestrator._interpret_tool_results")
    @patch("ai.orchestrator.execute_tool")
    @patch("ai.orchestrator.generate_response")
    def test_run_chat_still_fails_when_no_fallback_answer_exists(
        self,
        generate_response,
        execute_tool,
        interpret_tool_results,
    ):
        generate_response.return_value = _tool_call_response()
        execute_tool.side_effect = ToolExecutionError("rejected")
        interpret_tool_results.return_value = None

        with self.assertRaises(AIServiceError):
            run_chat("my card is lost", customer=object())
