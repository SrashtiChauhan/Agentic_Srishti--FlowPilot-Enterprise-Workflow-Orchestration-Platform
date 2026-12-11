import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from backend.database.models.workflow_execution import WorkflowExecutionDB
from backend.services.agent_execution_service import (
    AgentExecutionError,
    execute_agent,
)
from backend.services.workflow_engine import (
    WorkflowValidationError,
    get_execution_order,
)

class WorkflowExecutionError(RuntimeError):
    """Raised when a workflow cannot be executed."""


def mark_execution_failed(
    db: Session,
    execution: WorkflowExecutionDB,
    error: str,
) -> None:
    """Persist a failed workflow execution."""

    execution.status = "failed"
    execution.error = error
    execution.completed_at = datetime.now(timezone.utc)

    db.commit()

def prepare_workflow_execution(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate a workflow and return its nodes in execution order."""

    execution_order = get_execution_order(nodes, edges)

    nodes_by_id = {
        node["id"]: node
        for node in nodes
    }

    return [
        nodes_by_id[node_id]
        for node_id in execution_order
    ]


def execute_workflow(
    workflow_id: str,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    db: Session,
    initial_input: str,
) -> dict[str, Any]:
    """Execute a workflow containing supported trigger and agent nodes."""

    execution_id = str(uuid.uuid4())

    execution = WorkflowExecutionDB(
        id=execution_id,
        workflow_id=workflow_id,
        status="running",
        initial_input=initial_input,
        node_states={},
        started_at=datetime.now(timezone.utc),
    )

    db.add(execution)
    db.commit()

    
    try:
        ordered_nodes = prepare_workflow_execution(nodes, edges)
    except WorkflowValidationError as exc:
        mark_execution_failed(db, execution, str(exc))
        raise WorkflowExecutionError(str(exc)) from exc

    if not ordered_nodes:
        error = "Cannot execute an empty workflow."
        mark_execution_failed(db, execution, error)
        raise WorkflowExecutionError(error)

    # Validate that the workflow has exactly one trigger.
    trigger_nodes = [
        node
        for node in ordered_nodes
        if node.get("type") == "trigger"
    ]

    if len(trigger_nodes) != 1:
        error = "A workflow must contain exactly one trigger node."
        mark_execution_failed(db, execution, error)
        raise WorkflowExecutionError(error)

    
    # Verify that every node is reachable from the trigger.
    trigger_id = trigger_nodes[0]["id"]

    adjacency: dict[str, list[str]] = {
        node["id"]: [] for node in ordered_nodes
    }

    for edge in edges:
        adjacency[edge["source"]].append(edge["target"])

    reachable = {trigger_id}
    queue = deque([trigger_id])

    while queue:
        current = queue.popleft()

        for neighbor in adjacency[current]:
            if neighbor not in reachable:
                reachable.add(neighbor)
                queue.append(neighbor)

    if len(reachable) != len(ordered_nodes):
        error = "Workflow contains disconnected nodes."
        mark_execution_failed(db, execution, error)
        raise WorkflowExecutionError(error)


    # Keep the existing context and execution loop below this.
    context: dict[str, Any] = {
        "input": initial_input,
        "outputs": {},
    }


    for node in ordered_nodes:
        node_id = node["id"]
        node_type = node.get("type")

        node_states = dict(execution.node_states or {})
        node_states[node_id] = {
            "status": "running",
        }

        execution.node_states = node_states
        db.commit()

        try:
            if node_type == "trigger":
                context["outputs"][node_id] = {
                    "status": "completed",
                    "output": context["input"],
                }

            elif node_type == "agent":
                config = node.get("config") or {}
                agent_id = config.get("agentId")

                if not isinstance(agent_id, str) or not agent_id.strip():
                    raise WorkflowExecutionError(
                        f"Agent node '{node_id}' has no configured agentId."
                    )

                agent_input = context["input"]

                try:
                    result = execute_agent(
                        agent_id=agent_id,
                        user_input=agent_input,
                        db=db,
                    )
                except AgentExecutionError as exc:
                    raise WorkflowExecutionError(
                        f"Agent node '{node_id}' failed: {exc}"
                    ) from exc

                context["input"] = result["output"]

                agent_node_state = {
                    "status": "completed",
                    "output": result["output"],
                    "agent_id": result["agent_id"],
                    "model_name": result["model_name"],
                }

                structured_output = result.get("structured_output")

                if isinstance(structured_output, dict):
                    risk_assessment = structured_output.get("risk_assessment")

                    if isinstance(risk_assessment, dict):
                        agent_node_state["risk_assessment"] = risk_assessment

                context["outputs"][node_id] = agent_node_state

            else:
                raise WorkflowExecutionError(
                    f"Node '{node_id}' has unsupported type: {node_type!r}."
                )

        except WorkflowExecutionError as exc:
            node_states = dict(execution.node_states or {})
            node_states[node_id] = {
                "status": "failed",
                "error": str(exc),
            }
            execution.node_states = node_states

            mark_execution_failed(db, execution, str(exc))
            raise

        node_states = dict(execution.node_states or {})
        node_states[node_id] = context["outputs"][node_id]

        execution.node_states = node_states
        db.commit()

    execution.status = "completed"
    execution.final_output = context["input"]
    execution.completed_at = datetime.now(timezone.utc)

    db.commit()

    return {
        "status": "completed",
        "execution_id": execution.id,
        "outputs": context["outputs"],
        "final_output": context["input"],
    }
