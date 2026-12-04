
import unittest
from unittest.mock import MagicMock, patch

from backend.services.agent_execution_service import (
    AgentExecutionError,
    _execute_agent_with_tools,
    execute_agent,
    execute_agent_with_tools,
)
from backend.services.tool_execution_service import ToolExecutionError


class TestAgentExecutionService(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()

    def test_missing_agent_is_rejected(self):
        self.db.query.return_value.filter.return_value.first.return_value = None

        with self.assertRaisesRegex(AgentExecutionError, "Agent not found"):
            execute_agent("missing-agent", "Hello", self.db)

    def test_unsupported_provider_is_rejected(self):
        agent = MagicMock()
        agent.provider = "huggingface"

        self.db.query.return_value.filter.return_value.first.return_value = agent

        with self.assertRaisesRegex(
            AgentExecutionError,
            "not implemented yet",
        ):
            execute_agent("agent-123", "Hello", self.db)

    def test_missing_model_is_rejected(self):
        agent = MagicMock()
        agent.provider = "ollama"
        agent.model_name = "  "

        self.db.query.return_value.filter.return_value.first.return_value = agent

        with self.assertRaisesRegex(
            AgentExecutionError,
            "model configured",
        ):
            execute_agent("agent-123", "Hello", self.db)

    def test_structured_output_rejects_invalid_evidence_mode(self):
        from pydantic import ValidationError
        from backend.models.agent_output import AgentStructuredOutput

        invalid_output = {
            "status": "completed",
            "summary": "Investigation completed.",
            "risk_assessment": {
                "level": "low",
                "score": 10,
                "reason": "Low risk detected.",
            },
            "evidence": [
                {
                    "tool_id": "ip_reputation",
                    "mode": "real",
                    "result": {
                        "ip_address": "8.8.8.8",
                        "risk_level": "low",
                        "score": 10,
                    },
                }
            ],
        }

        with self.assertRaises(ValidationError):
            AgentStructuredOutput.model_validate(invalid_output)

    @patch("backend.services.agent_execution_service.generate_response")
    def test_successful_agent_execution(self, mock_generate):
        agent = MagicMock()
        agent.id = "agent-123"
        agent.name = "Test Agent"
        agent.provider = "ollama"
        agent.tool_bindings = []
        agent.model_name = "gemma3:4b"
        agent.system_prompt = "You are a helpful assistant."
        agent.temperature = 0.2

        self.db.query.return_value.filter.return_value.first.return_value = agent
        mock_generate.return_value = "Hello from FlowPilot!"

        result = execute_agent("agent-123", "Say hello", self.db)

        self.assertEqual(result["agent_id"], "agent-123")
        self.assertEqual(result["agent_name"], "Test Agent")
        self.assertEqual(result["model_name"], "gemma3:4b")
        self.assertEqual(result["output"], "Hello from FlowPilot!")

        mock_generate.assert_called_once_with(
            model_name="gemma3:4b",
            system_prompt="You are a helpful assistant.",
            user_input="Say hello",
            temperature=0.2,
        )


    @patch("backend.services.agent_execution_service.generate_response")
    def test_json_output_without_tools(self, mock_generate):
        agent = MagicMock()
        agent.id = "agent-json-123"
        agent.name = "JSON Test Agent"
        agent.provider = "ollama"
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a helpful assistant."
        agent.temperature = 0.2
        agent.tool_bindings = []
        agent.output_format = "json"

        self.db.query.return_value.filter.return_value.first.return_value = agent

        mock_generate.return_value = (
            '{"status":"completed",'
            '"summary":"The task was completed successfully.",'
            '"risk_assessment":{'
            '"level":"low",'
            '"score":10,'
            '"reason":"No significant risk was identified."'
            '}}'
        )

        result = execute_agent(
            "agent-json-123",
            "Explain a harmless programming concept.",
            self.db,
        )

        self.assertEqual(result["agent_id"], "agent-json-123")
        self.assertEqual(result["output"], __import__("json").dumps(
            result["structured_output"]
        ))

        self.assertEqual(
            result["structured_output"]["status"],
            "completed",
        )
        self.assertEqual(
            result["structured_output"]["risk_assessment"]["level"],
            "low",
        )
        self.assertEqual(
            result["structured_output"]["risk_assessment"]["score"],
            10,
        )
        self.assertEqual(result["structured_output"]["evidence"], [])

        mock_generate.assert_called_once()
        self.assertIn(
            "response_format",
            mock_generate.call_args.kwargs,
        )


    @patch("backend.services.agent_execution_service.generate_response")
    def test_invalid_json_output_is_rejected(self, mock_generate):
        agent = MagicMock()
        agent.provider = "ollama"
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a helpful assistant."
        agent.temperature = 0.2
        agent.tool_bindings = []
        agent.output_format = "json"

        self.db.query.return_value.filter.return_value.first.return_value = agent

        mock_generate.return_value = '{"status":"completed","summary":'

        with self.assertRaisesRegex(
            AgentExecutionError,
            "Structured output generation or validation failed",
        ):
            execute_agent(
                "agent-json-123",
                "Test invalid JSON",
                self.db,
            )

    @patch("backend.services.agent_execution_service.chat_with_ollama")
    @patch("backend.services.agent_execution_service.generate_structured_output_from_messages")
    @patch("backend.services.agent_execution_service.execute_tool")
    def test_json_output_includes_backend_generated_tool_evidence(
        self,
        mock_execute_tool,
        mock_generate_structured,
        mock_chat,
    ):
        agent = MagicMock()
        agent.id = "agent-json-tools"
        agent.name = "JSON Security Agent"
        agent.provider = "ollama"
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a security assistant."
        agent.temperature = 0.2
        agent.tool_bindings = ["ip_reputation"]
        agent.output_format = "json"

        self.db.query.return_value.filter.return_value.first.return_value = agent

        mock_chat.side_effect = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-789",
                        "function": {
                            "name": "ip_reputation",
                            "arguments": {"ip_address": "8.8.8.8"},
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": "The IP has a low simulated risk score.",
            },
        ]

        tool_result = {
            "ip_address": "8.8.8.8",
            "risk_level": "low",
            "score": 10,
        }
        mock_execute_tool.return_value = tool_result

        mock_generate_structured.return_value = {
            "status": "completed",
            "summary": "IP reputation check completed.",
            "risk_assessment": {
                "level": "low",
                "score": 10,
                "reason": "The simulated tool returned a low risk score.",
            },
            "evidence": [
                {
                    "tool_id": "ip_reputation",
                    "mode": "simulated",
                    "result": tool_result,
                }
            ],
        }

        result = execute_agent(
            "agent-json-tools",
            "Investigate 8.8.8.8",
            self.db,
        )

        self.assertEqual(
            result["structured_output"]["evidence"][0]["tool_id"],
            "ip_reputation",
        )
        self.assertEqual(
            result["structured_output"]["evidence"][0]["mode"],
            "simulated",
        )
        self.assertEqual(
            result["structured_output"]["evidence"][0]["result"],
            tool_result,
        )

        mock_execute_tool.assert_called_once_with(
            tool_id="ip_reputation",
            arguments={"ip_address": "8.8.8.8"},
            allowed_tool_ids=["ip_reputation"],
        )

        mock_generate_structured.assert_called_once()

        passed_evidence = mock_generate_structured.call_args.kwargs["evidence"]
        self.assertEqual(
            passed_evidence,
            [
                {
                    "tool_id": "ip_reputation",
                    "mode": "simulated",
                    "result": tool_result,
                }
            ],
        )
    
    @patch("backend.services.agent_execution_service.generate_response")
    def test_model_failure_is_wrapped(self, mock_generate):
        agent = MagicMock()
        agent.provider = "ollama"
        agent.tool_bindings = []
        agent.model_name = "gemma3:4b"
        agent.system_prompt = "You are helpful."
        agent.temperature = 0.2

        self.db.query.return_value.filter.return_value.first.return_value = agent
        mock_generate.side_effect = RuntimeError("Ollama is unavailable")

        with self.assertRaisesRegex(
            AgentExecutionError,
            "Ollama is unavailable",
        ):
            execute_agent("agent-123", "Hello", self.db)


    
    @patch("backend.services.agent_execution_service.execute_tool")
    @patch("backend.services.agent_execution_service.chat_with_ollama")
    def test_agent_executes_authorized_tool_and_returns_final_response(
        self,
        mock_chat,
        mock_execute_tool,
    ):
        agent = MagicMock()
        agent.id = "agent-123"
        agent.name = "Security Agent"
        agent.provider = "ollama"
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a security assistant."
        agent.temperature = 0.2
        agent.tool_bindings = ["ip_reputation"]

        self.db.query.return_value.filter.return_value.first.return_value = agent

        mock_chat.side_effect = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-123",
                        "function": {
                            "name": "ip_reputation",
                            "arguments": {"ip_address": "8.8.8.8"},
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": "The IP has a low simulated risk score of 10.",
            },
        ]

        mock_execute_tool.return_value = {
            "ip_address": "8.8.8.8",
            "risk_level": "low",
            "score": 10,
        }

        result = execute_agent("agent-123", "Investigate 8.8.8.8", self.db)

        self.assertEqual(
            result["output"],
            "The IP has a low simulated risk score of 10.",
        )

        mock_execute_tool.assert_called_once_with(
            tool_id="ip_reputation",
            arguments={"ip_address": "8.8.8.8"},
            allowed_tool_ids=["ip_reputation"],
        )

        self.assertEqual(mock_chat.call_count, 2)

        second_call_messages = mock_chat.call_args_list[1].kwargs["messages"]

        self.assertEqual(second_call_messages[-1]["role"], "tool")
        self.assertEqual(second_call_messages[-1]["tool_name"], "ip_reputation")



    @patch("backend.services.agent_execution_service.chat_with_ollama")
    def test_ip_reputation_request_executes_fallback_when_model_skips_tool(
        self, mock_chat
    ):
        agent = MagicMock()
        agent.tool_bindings = ["ip_reputation"]
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a security assistant."
        agent.temperature = 0.2

        mock_chat.side_effect = [
            {
                "role": "assistant",
                "content": "I will assess this IP.",
                "tool_calls": [],
            },
            {
                "role": "assistant",
                "content": "The IP reputation check completed.",
                "tool_calls": [],
            },
        ]

        output, evidence, messages = _execute_agent_with_tools(
            agent,
            "Check the reputation of IP address 8.8.8.8.",
        )

        self.assertEqual(
            output,
            "The IP reputation check completed.",
        )
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["tool_id"], "ip_reputation")
        self.assertEqual(
            evidence[0]["result"]["ip_address"],
            "8.8.8.8",
        )
        self.assertEqual(messages[-1]["role"], "assistant")

        tool_messages = [
            message
            for message in messages
            if message.get("role") == "tool"
        ]
        self.assertEqual(len(tool_messages), 1)
        self.assertEqual(tool_messages[0]["tool_name"], "ip_reputation")
        self.assertEqual(mock_chat.call_count, 2)


    
    @patch("backend.services.agent_execution_service.chat_with_ollama")
    def test_unimplemented_selected_tool_is_rejected(self, mock_chat):
        agent = MagicMock()
        agent.tool_bindings = ["aws_api"]
        agent.model_name = "qwen3:4b"

        with self.assertRaisesRegex(
            AgentExecutionError,
            "not executable yet",
        ):
            execute_agent_with_tools(agent, "Inspect an AWS resource")

        mock_chat.assert_not_called()

    @patch("backend.services.agent_execution_service.execute_tool")
    @patch("backend.services.agent_execution_service.chat_with_ollama")
    def test_unauthorized_model_tool_request_is_rejected(
        self,
        mock_chat,
        mock_execute_tool,
    ):
        agent = MagicMock()
        agent.tool_bindings = ["ip_reputation"]
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a security assistant."
        agent.temperature = 0.2

        mock_chat.return_value = {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call-456",
                    "function": {
                        "name": "aws_api",
                        "arguments": {
                            "operation": "inspect_resource",
                            "resource_id": "test-resource",
                        },
                    },
                }
            ],
        }

        mock_execute_tool.side_effect = ToolExecutionError(
            "Agent is not authorized to use tool 'aws_api'."
        )

        with self.assertRaisesRegex(
            AgentExecutionError,
            "not authorized",
        ):
            execute_agent_with_tools(agent, "Inspect this resource")

        mock_execute_tool.assert_called_once()

    @patch("backend.services.agent_execution_service.chat_with_ollama")
    def test_tool_call_round_limit_is_enforced(self, mock_chat):
        agent = MagicMock()
        agent.tool_bindings = ["ip_reputation"]
        agent.model_name = "qwen3:4b"
        agent.system_prompt = "You are a security assistant."
        agent.temperature = 0.2

        mock_chat.return_value = {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call-repeat",
                    "function": {
                        "name": "ip_reputation",
                        "arguments": {"ip_address": "8.8.8.8"},
                    },
                }
            ],
        }

        with patch(
            "backend.services.agent_execution_service.execute_tool",
            return_value={
                "ip_address": "8.8.8.8",
                "risk_level": "low",
                "score": 10,
            },
        ):
            with self.assertRaisesRegex(
                AgentExecutionError,
                "maximum number of tool-call rounds",
            ):
                execute_agent_with_tools(agent, "Investigate this IP")

        self.assertEqual(mock_chat.call_count, 4)




if __name__ == "__main__":
    unittest.main()
