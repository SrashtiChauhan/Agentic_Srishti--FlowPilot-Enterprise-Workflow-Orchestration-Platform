import ipaddress
import json
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session


from backend.models.agent_output import (
    AgentModelOutput,
    AgentStructuredOutput,
    ToolEvidence,
)
from backend.services.tool_registry import get_tool
from backend.database.models.agent import AgentDB
from backend.services.ollama_service import (
    chat_with_ollama,
    generate_response,
)
from backend.services.tool_execution_service import (
    ToolExecutionError,
    execute_tool,
)


class AgentExecutionError(RuntimeError):
    """Raised when an agent cannot be executed."""


MAX_TOOL_ROUNDS = 3

# Only tools with implemented execution logic belong here.
EXECUTABLE_TOOL_IDS = {"ip_reputation"}


def _get_required_ip_reputation_address(
    user_input: str,
) -> str | None:
    """Extract an IP address when the user explicitly requests a reputation check."""

    reputation_intent = re.search(
        r"\b(check|investigate|analyze|assess|lookup|look up)\b"
        r".{0,80}\b(reputation|rep|threat|malicious)\b"
        r"|\b(reputation|rep|threat)\b.{0,80}\b(ip|address)\b",
        user_input,
        flags=re.IGNORECASE,
    )

    if not reputation_intent:
        return None

    candidates = re.findall(
        r"(?<![A-Za-z0-9])"
        r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}"
        r"|(?<![A-Fa-f0-9:])"
        r"[A-Fa-f0-9:]{2,}(?:%[A-Za-z0-9_.-]+)?"
        r"(?![A-Fa-f0-9:])",
        user_input,
    )

    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue

    raise AgentExecutionError(
        "An IP reputation request requires a valid IP address."
    )

def generate_structured_output(
    agent: AgentDB,
    user_input: str,
    evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate and validate structured JSON output from the model."""

    try:
        raw_output = generate_response(
            model_name=agent.model_name,
            system_prompt=agent.system_prompt,
            user_input=user_input,
            temperature=agent.temperature,
            response_format=AgentModelOutput.model_json_schema(),
        )

        model_output = AgentModelOutput.model_validate_json(raw_output)

        structured_output = AgentStructuredOutput.model_validate(
            {
                **model_output.model_dump(),
                "evidence": evidence or [],
            }
        )

    except (RuntimeError, ValidationError, ValueError) as exc:
        raise AgentExecutionError(
            f"Structured output generation or validation failed: {exc}"
        ) from exc

    return structured_output.model_dump(mode="json")


def generate_structured_output_from_messages(
    agent: AgentDB,
    messages: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate structured output using the completed tool conversation."""

    try:
        response = chat_with_ollama(
            model_name=agent.model_name,
            messages=messages,
            temperature=agent.temperature,
            response_format=AgentModelOutput.model_json_schema(),
        )

        raw_output = response.get("content", "")

        if not isinstance(raw_output, str) or not raw_output.strip():
            raise AgentExecutionError(
                "The model returned an empty structured response."
            )

        model_output = AgentModelOutput.model_validate_json(raw_output)

        structured_output = AgentStructuredOutput.model_validate(
            {
                **model_output.model_dump(),
                "evidence": evidence,
            }
        )

    except (RuntimeError, ValidationError, ValueError) as exc:
        raise AgentExecutionError(
            f"Structured output generation or validation failed: {exc}"
        ) from exc

    return structured_output.model_dump(mode="json")

def build_ollama_tool(tool_id: str) -> dict[str, Any]:
    """Convert a registered tool into Ollama's function format."""

    tool = get_tool(tool_id)

    if tool is None:
        raise AgentExecutionError(
            f"Tool '{tool_id}' is not registered."
        )

    return {
        "type": "function",
        "function": {
            "name": tool["id"],
            "description": tool["description"],
            "parameters": tool["input_schema"],
        },
    }

def _execute_agent_with_tools(
    agent: AgentDB,
    user_input: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Run an Ollama agent with its authorized tools."""

    allowed_tool_ids = list(agent.tool_bindings or [])

    unsupported_tools = (
        set(allowed_tool_ids) - EXECUTABLE_TOOL_IDS
    )

    if unsupported_tools:
        raise AgentExecutionError(
            "These selected tools are registered but not executable yet: "
            + ", ".join(sorted(unsupported_tools))
        )

    ollama_tools = [
        build_ollama_tool(tool_id)
        for tool_id in allowed_tool_ids
    ]

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": agent.system_prompt,
        },
        {
            "role": "user",
            "content": user_input,
        },
    ]
    evidence: list[dict[str, Any]] = []

    for round_number in range(MAX_TOOL_ROUNDS + 1):
        try:
            assistant_message = chat_with_ollama(
                model_name=agent.model_name,
                messages=messages.copy(),
                temperature=agent.temperature,
                tools=ollama_tools,
            )
        except RuntimeError as exc:
            raise AgentExecutionError(str(exc)) from exc

        tool_calls = assistant_message.get("tool_calls") or []

        if not tool_calls:
            output = assistant_message.get("content", "")

            if not isinstance(output, str) or not output.strip():
                raise AgentExecutionError(
                    "The model returned an empty response."
                )

            required_ip = _get_required_ip_reputation_address(user_input)

            if required_ip:
                verified_evidence = any(
                    item.get("tool_id") == "ip_reputation"
                    and item.get("result", {}).get("ip_address") == required_ip
                    for item in evidence
                )

                if not verified_evidence:
                    if round_number >= MAX_TOOL_ROUNDS:
                        raise AgentExecutionError(
                            "Agent exceeded the maximum number of tool-call rounds."
                        )

                    try:
                        result = execute_tool(
                            tool_id="ip_reputation",
                            arguments={"ip_address": required_ip},
                            allowed_tool_ids=allowed_tool_ids,
                        )
                    except ToolExecutionError as exc:
                        raise AgentExecutionError(str(exc)) from exc

                    tool_definition = get_tool("ip_reputation")

                    if tool_definition is None:
                        raise AgentExecutionError(
                            "Tool 'ip_reputation' is no longer registered."
                        )

                    evidence.append(
                        {
                            "tool_id": "ip_reputation",
                            "mode": tool_definition["mode"],
                            "result": result,
                        }
                    )
                    messages.append(assistant_message)

                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": "ip_reputation",
                            "content": json.dumps(result),
                        }
                    )

                    continue

            messages.append(assistant_message)

            return output.strip(), evidence, messages

        if round_number >= MAX_TOOL_ROUNDS:
            raise AgentExecutionError(
                "Agent exceeded the maximum number of tool-call rounds."
            )

        messages.append(assistant_message)

        for tool_call in tool_calls:
            function = tool_call.get("function", {})
            tool_id = function.get("name")
            arguments = function.get("arguments")

            if not isinstance(tool_id, str):
                raise AgentExecutionError(
                    "The model returned an invalid tool name."
                )

            if not isinstance(arguments, dict):
                raise AgentExecutionError(
                    "The model returned invalid tool arguments."
                )

            try:
                result = execute_tool(
                    tool_id=tool_id,
                    arguments=arguments,
                    allowed_tool_ids=allowed_tool_ids,
                )
            except ToolExecutionError as exc:
                raise AgentExecutionError(str(exc)) from exc

            tool_definition = get_tool(tool_id)

            if tool_definition is None:
                raise AgentExecutionError(
                    f"Tool '{tool_id}' is no longer registered."
                )

            evidence.append(
                {
                    "tool_id": tool_id,
                    "mode": tool_definition["mode"],
                    "result": result,
                }
            )

            messages.append(
                {
                    "role": "tool",
                    "tool_name": tool_id,
                    "content": json.dumps(result),
                }
            )

    raise AgentExecutionError(
        "Agent execution ended without a final response."
    )

def execute_agent_with_tools(
    agent: AgentDB,
    user_input: str,
) -> str:
    """Run an agent with tools and return its final text response."""

    output, _, _ = _execute_agent_with_tools(
        agent=agent,
        user_input=user_input,
    )

    return output


def execute_agent(
    agent_id: str,
    user_input: str,
    db: Session,
) -> dict[str, Any]:
    """Load a saved agent and execute it using its configured provider."""

    agent = (
        db.query(AgentDB)
        .filter(AgentDB.id == agent_id)
        .first()
    )

    if agent is None:
        raise AgentExecutionError("Agent not found.")

    if agent.provider != "ollama":
        raise AgentExecutionError(
            f"Provider '{agent.provider}' is not implemented yet."
        )

    if not agent.model_name or not agent.model_name.strip():
        raise AgentExecutionError(
            "The agent does not have a model configured."
        )

    output_format = getattr(agent, "output_format", "text")
    structured_output = None

    required_ip = _get_required_ip_reputation_address(user_input)

    if required_ip and "ip_reputation" not in (agent.tool_bindings or []):
        raise AgentExecutionError(
            "This request requires the 'ip_reputation' tool, "
            "but the agent is not authorized to use it."
        )

    try:
        if output_format == "json":
            if agent.tool_bindings:
                _, evidence, messages = _execute_agent_with_tools(
                    agent=agent,
                    user_input=user_input,
                )

                # Exclude the intermediate plain-text response.
                messages = messages[:-1]

                structured_output = generate_structured_output_from_messages(
                    agent=agent,
                    messages=messages,
                    evidence=evidence,
                )
            else:
                structured_output = generate_structured_output(
                    agent=agent,
                    user_input=user_input,
                )

            output = json.dumps(structured_output)

        elif agent.tool_bindings:
            output = execute_agent_with_tools(
                agent=agent,
                user_input=user_input,
            )

        else:
            output = generate_response(
                model_name=agent.model_name,
                system_prompt=agent.system_prompt,
                user_input=user_input,
                temperature=agent.temperature,
            )

    except (RuntimeError, AgentExecutionError) as exc:
        if isinstance(exc, AgentExecutionError):
            raise
        raise AgentExecutionError(str(exc)) from exc


    result = {
        "agent_id": agent.id,
        "agent_name": agent.name,
        "model_name": agent.model_name,
        "output": output,
    }

    if output_format == "json":
        result["structured_output"] = structured_output

    return result