
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from backend.routes.workflows import (
    get_workflow_execution,
    get_workflow_executions,
    run_workflow,
)
from backend.schemas.workflow import WorkflowRunRequest
from backend.services.workflow_execution_service import WorkflowExecutionError


class TestRunWorkflowEndpoint(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.request = WorkflowRunRequest(
            initial_input="Summarize this support ticket."
        )

    def test_missing_workflow_returns_404(self):
        self.db.execute.return_value.scalar_one_or_none.return_value = None

        with self.assertRaises(HTTPException) as context:
            run_workflow(
                workflow_id="missing-workflow",
                request=self.request,
                db=self.db,
            )

        self.assertEqual(context.exception.status_code, 404)

    @patch("backend.routes.workflows.execute_workflow")
    def test_valid_workflow_executes(self, mock_execute):
        workflow = MagicMock()
        workflow.id = "workflow-123"
        workflow.nodes = [{"id": "trigger", "type": "trigger"}]
        workflow.edges = []
        self.db.execute.return_value.scalar_one_or_none.return_value = workflow
        mock_execute.return_value = {
            "status": "completed",
            "final_output": "Ticket summary",
            "outputs": {},
        }

        result = run_workflow(
            workflow_id="workflow-123",
            request=self.request,
            db=self.db,
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["final_output"], "Ticket summary")

        mock_execute.assert_called_once_with(
            workflow_id="workflow-123",
            nodes=workflow.nodes,
            edges=workflow.edges,
            db=self.db,
            initial_input="Summarize this support ticket.",
        )

    @patch("backend.routes.workflows.execute_workflow")
    def test_execution_error_returns_422(self, mock_execute):
        workflow = MagicMock()
        workflow.nodes = []
        workflow.edges = []

        self.db.execute.return_value.scalar_one_or_none.return_value = workflow
        mock_execute.side_effect = WorkflowExecutionError(
            "Cannot execute an empty workflow."
        )

        with self.assertRaises(HTTPException) as context:
            run_workflow(
                workflow_id="workflow-123",
                request=self.request,
                db=self.db,
            )

        self.assertEqual(context.exception.status_code, 422)
        self.assertIn("empty workflow", context.exception.detail)


class TestWorkflowExecutionHistoryEndpoints(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()

    def test_missing_workflow_execution_list_returns_404(self):
        self.db.get.return_value = None

        with self.assertRaises(HTTPException) as context:
            get_workflow_executions(
                workflow_id="missing-workflow",
                db=self.db,
            )

        self.assertEqual(context.exception.status_code, 404)
        self.assertEqual(context.exception.detail, "Workflow not found.")

    def test_execution_list_returns_newest_first_results(self):
        workflow = MagicMock()
        self.db.get.return_value = workflow

        executions = [MagicMock(), MagicMock()]
        self.db.execute.return_value.scalars.return_value.all.return_value = (
            executions
        )

        result = get_workflow_executions(
            workflow_id="workflow-123",
            db=self.db,
        )

        self.assertEqual(result["workflow_id"], "workflow-123")
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["executions"], executions)

    def test_missing_workflow_for_execution_detail_returns_404(self):
        self.db.get.return_value = None

        with self.assertRaises(HTTPException) as context:
            get_workflow_execution(
                workflow_id="missing-workflow",
                execution_id="execution-123",
                db=self.db,
            )

        self.assertEqual(context.exception.status_code, 404)
        self.assertEqual(context.exception.detail, "Workflow not found.")

    def test_missing_execution_returns_404(self):
        workflow = MagicMock()
        self.db.get.return_value = workflow
        self.db.execute.return_value.scalar_one_or_none.return_value = None

        with self.assertRaises(HTTPException) as context:
            get_workflow_execution(
                workflow_id="workflow-123",
                execution_id="missing-execution",
                db=self.db,
            )

        self.assertEqual(context.exception.status_code, 404)
        self.assertEqual(
            context.exception.detail,
            "Workflow execution not found.",
        )

    def test_execution_detail_returns_matching_execution(self):
        workflow = MagicMock()
        execution = MagicMock()

        self.db.get.return_value = workflow
        self.db.execute.return_value.scalar_one_or_none.return_value = execution

        result = get_workflow_execution(
            workflow_id="workflow-123",
            execution_id="execution-123",
            db=self.db,
        )

        self.assertIs(result, execution)

if __name__ == "__main__":
    unittest.main()
