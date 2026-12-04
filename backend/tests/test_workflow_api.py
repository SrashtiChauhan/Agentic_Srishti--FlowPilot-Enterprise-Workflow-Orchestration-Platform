
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.sql.selectable import Select

from backend.main import app
from backend.database.database import get_db


class FakeWorkflow:
    def __init__(
        self,
        workflow_id="workflow-123",
        name="Test Workflow",
        description="Workflow description",
        status="Draft",
        nodes=None,
        edges=None,
    ):
        self.id = workflow_id
        self.name = name
        self.description = description
        self.status = status
        self.nodes = nodes or []
        self.edges = edges or []


class FakeResult:
    def __init__(self, workflows):
        self.workflows = workflows

    def scalar_one_or_none(self):
        return self.workflows[0] if self.workflows else None

    def scalars(self):
        return self

    def all(self):
        return self.workflows


class FakeDatabase:
    def __init__(self, workflow=None):
        self.workflows = {}

        if workflow is not None:
            self.workflows[workflow.id] = workflow

    def execute(self, statement):
        if not isinstance(statement, Select):
            raise TypeError("Expected a SQLAlchemy Select statement")

        compiled = statement.compile()
        params = compiled.params

        workflow_id = next(
            (
                value
                for key, value in params.items()
                if "id" in key
            ),
            None,
        )

        if workflow_id is not None:
            workflow = self.workflows.get(workflow_id)
            return FakeResult([workflow] if workflow else [])

        return FakeResult(list(self.workflows.values()))

    def add(self, workflow):
        self.workflows[workflow.id] = workflow

    def commit(self):
        pass

    def refresh(self, workflow):
        pass

    def delete(self, workflow):
        self.workflows.pop(workflow.id, None)


class WorkflowAPITests(unittest.TestCase):
    def setUp(self):
        self.workflow = FakeWorkflow()
        self.database = FakeDatabase(self.workflow)

        def override_get_db():
            yield self.database

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()

    @staticmethod
    def valid_workflow_payload(name="Test Workflow"):
        return {
            "name": name,
            "description": "Workflow description",
            "status": "Draft",
            "nodes": [
                {
                    "id": "trigger-1",
                    "type": "trigger",
                    "title": "Manual Trigger",
                    "subtitle": "Start workflow",
                    "position": {"x": 100, "y": 100},
                    "status": "idle",
                    "config": {"triggerType": "manual"},
                }
            ],
            "edges": [],
        }

    def test_create_workflow(self):
        response = self.client.post(
            "/workflows/",
            json=self.valid_workflow_payload(),
        )

        self.assertEqual(response.status_code, 200)

        created = response.json()

        self.assertTrue(created["id"])
        self.assertEqual(created["name"], "Test Workflow")
        self.assertEqual(len(self.database.workflows), 2)

    def test_list_workflows(self):
        response = self.client.get("/workflows/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["workflows"]), 1)
        self.assertEqual(
            response.json()["workflows"][0]["id"],
            "workflow-123",
        )

    def test_get_workflow(self):
        response = self.client.get("/workflows/workflow-123")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Test Workflow")


    def test_get_missing_workflow_returns_404(self):
        response = self.client.get("/workflows/missing-workflow")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Workflow not found.")

    def test_update_missing_workflow_returns_404(self):
        response = self.client.put(
            "/workflows/missing-workflow",
            json=self.valid_workflow_payload("Updated Workflow"),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Workflow not found.")

    def test_delete_missing_workflow_returns_404(self):
        response = self.client.delete("/workflows/missing-workflow")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Workflow not found.")

    def test_update_workflow_does_not_create_duplicate(self):
        response = self.client.put(
            "/workflows/workflow-123",
            json=self.valid_workflow_payload("Updated Workflow"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], "workflow-123")
        self.assertEqual(response.json()["name"], "Updated Workflow")
        self.assertEqual(len(self.database.workflows), 1)

    def test_delete_workflow(self):
        response = self.client.delete("/workflows/workflow-123")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.database.workflows), 0)

    @patch("backend.routes.workflows.execute_workflow")
    def test_run_workflow_returns_success(self, mock_execute):
        mock_execute.return_value = {
            "status": "completed",
            "outputs": {"trigger-1": "Hello"},
            "final_output": "Hello",
        }

        response = self.client.post(
            "/workflows/workflow-123/run",
            json={"initial_input": "Hello"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "completed")
        mock_execute.assert_called_once()

    def test_missing_workflow_run_returns_404(self):
        self.database.workflows.clear()

        response = self.client.post(
            "/workflows/missing-workflow/run",
            json={"initial_input": "Hello"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Workflow not found.")

    @patch("backend.routes.workflows.execute_workflow")
    def test_execution_error_returns_422(self, mock_execute):
        from backend.services.workflow_execution_service import (
            WorkflowExecutionError,
        )

        mock_execute.side_effect = WorkflowExecutionError(
            "Workflow contains disconnected nodes."
        )

        response = self.client.post(
            "/workflows/workflow-123/run",
            json={"initial_input": "Hello"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("disconnected", response.json()["detail"])

    def test_empty_input_returns_422(self):
        response = self.client.post(
            "/workflows/workflow-123/run",
            json={"initial_input": ""},
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
