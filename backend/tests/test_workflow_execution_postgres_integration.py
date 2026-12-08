import unittest
import uuid
from datetime import datetime, timezone

from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.database.models.workflow import WorkflowDB
from backend.database.models.workflow_execution import WorkflowExecutionDB


from backend.services.workflow_execution_service import (
    WorkflowExecutionError,
    execute_workflow,
)

TEST_DATABASE_URL = dotenv_values("backend/.env").get("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not configured")

test_url = make_url(TEST_DATABASE_URL)

if test_url.database != "agentic_srishti_test":
    raise RuntimeError(
        "Integration tests may only run against agentic_srishti_test"
    )

test_engine = create_engine(TEST_DATABASE_URL)


class WorkflowExecutionPostgresIntegrationTests(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        test_engine.dispose()
        super().tearDownClass()

    def test_execution_record_persists(self):
        workflow_id = str(uuid.uuid4())
        execution_id = str(uuid.uuid4())
        unique_name = f"Execution Persistence Test {workflow_id[:8]}"

        started_at = datetime.now(timezone.utc)

        try:
            # Create a temporary parent workflow.
            with Session(test_engine) as db:
                workflow = WorkflowDB(
                    id=workflow_id,
                    name=unique_name,
                    description="Temporary execution integration test",
                    status="Draft",
                    nodes=[],
                    edges=[],
                )
                db.add(workflow)
                db.commit()

            # Create an execution record.
            with Session(test_engine) as db:
                execution = WorkflowExecutionDB(
                    id=execution_id,
                    workflow_id=workflow_id,
                    status="running",
                    initial_input="Integration test input",
                    node_states={
                        "trigger-1": {
                            "status": "completed",
                            "output": "Integration test input",
                        }
                    },
                    started_at=started_at,
                )
                db.add(execution)
                db.commit()

            # Verify persistence in a separate session.
            with Session(test_engine) as db:
                saved = db.get(WorkflowExecutionDB, execution_id)

                self.assertIsNotNone(saved)
                self.assertEqual(saved.workflow_id, workflow_id)
                self.assertEqual(saved.status, "running")
                self.assertEqual(
                    saved.initial_input,
                    "Integration test input",
                )
                self.assertEqual(
                    saved.node_states["trigger-1"]["status"],
                    "completed",
                )
                self.assertIsNone(saved.final_output)
                self.assertIsNone(saved.error)
                self.assertIsNone(saved.completed_at)

            # Update the execution and verify the result persists.
            with Session(test_engine) as db:
                saved = db.get(WorkflowExecutionDB, execution_id)
                saved.status = "completed"
                saved.final_output = "Integration test output"
                saved.completed_at = datetime.now(timezone.utc)
                db.commit()

            with Session(test_engine) as db:
                updated = db.get(WorkflowExecutionDB, execution_id)

                self.assertEqual(updated.status, "completed")
                self.assertEqual(
                    updated.final_output,
                    "Integration test output",
                )
                self.assertIsNotNone(updated.completed_at)

        finally:
            # Delete only records created by this test.
            with Session(test_engine) as db:
                execution = db.get(WorkflowExecutionDB, execution_id)
                if execution is not None:
                    db.delete(execution)
                    db.commit()

                workflow = db.get(WorkflowDB, workflow_id)
                if workflow is not None:
                    db.delete(workflow)
                    db.commit()


    def test_trigger_workflow_execution_lifecycle_persists(self):
        workflow_id = str(uuid.uuid4())
        unique_name = f"Workflow Lifecycle Test {workflow_id[:8]}"

        nodes = [
            {
                "id": "trigger-1",
                "type": "trigger",
                "title": "Test Trigger",
            }
        ]
        edges = []
        initial_input = "Persist this workflow input."

        try:
            with Session(test_engine) as db:
                workflow = WorkflowDB(
                    id=workflow_id,
                    name=unique_name,
                    description="Temporary workflow lifecycle integration test",
                    status="Draft",
                    nodes=nodes,
                    edges=edges,
                )
                db.add(workflow)
                db.commit()

            with Session(test_engine) as db:
                result = execute_workflow(
                    workflow_id=workflow_id,
                    nodes=nodes,
                    edges=edges,
                    db=db,
                    initial_input=initial_input,
                )

                self.assertEqual(result["status"], "completed")
                self.assertIn("execution_id", result)
                self.assertEqual(result["final_output"], initial_input)

                execution_id = result["execution_id"]

            # Verify the complete lifecycle in a separate database session.
            with Session(test_engine) as db:
                saved = db.get(WorkflowExecutionDB, execution_id)

                self.assertIsNotNone(saved)
                self.assertEqual(saved.workflow_id, workflow_id)
                self.assertEqual(saved.status, "completed")
                self.assertEqual(saved.initial_input, initial_input)
                self.assertEqual(saved.final_output, initial_input)
                self.assertIsNone(saved.error)
                self.assertIsNotNone(saved.started_at)
                self.assertIsNotNone(saved.completed_at)

                self.assertEqual(
                    saved.node_states["trigger-1"]["status"],
                    "completed",
                )
                self.assertEqual(
                    saved.node_states["trigger-1"]["output"],
                    initial_input,
                )

        finally:
            # Delete only the records created by this test.
            with Session(test_engine) as db:
                if "execution_id" in locals():
                    execution = db.get(
                        WorkflowExecutionDB,
                        execution_id,
                    )
                    if execution is not None:
                        db.delete(execution)
                        db.commit()

                workflow = db.get(WorkflowDB, workflow_id)
                if workflow is not None:
                    db.delete(workflow)
                    db.commit()


    def test_failed_workflow_execution_persists(self):
        workflow_id = str(uuid.uuid4())
        unique_name = f"Workflow Failure Test {workflow_id[:8]}"

        nodes = [
            {
                "id": "trigger-1",
                "type": "trigger",
                "title": "Test Trigger",
            },
            {
                "id": "unsupported-1",
                "type": "unsupported",
                "title": "Unsupported Node",
            },
        ]

        edges = [
            {
                "source": "trigger-1",
                "target": "unsupported-1",
            }
        ]

        initial_input = "Test failure persistence."

        try:
            with Session(test_engine) as db:
                workflow = WorkflowDB(
                    id=workflow_id,
                    name=unique_name,
                    description="Temporary workflow failure integration test",
                    status="Draft",
                    nodes=nodes,
                    edges=edges,
                )
                db.add(workflow)
                db.commit()

            execution_id = None

            with Session(test_engine) as db:
                with self.assertRaises(WorkflowExecutionError):
                    execute_workflow(
                        workflow_id=workflow_id,
                        nodes=nodes,
                        edges=edges,
                        db=db,
                        initial_input=initial_input,
                    )

                # The failed execution was committed before the exception.
                saved_executions = (
                    db.query(WorkflowExecutionDB)
                    .filter(
                        WorkflowExecutionDB.workflow_id == workflow_id
                    )
                    .all()
                )

                self.assertEqual(len(saved_executions), 1)
                execution_id = saved_executions[0].id

            # Verify failure details in a separate database session.
            with Session(test_engine) as db:
                saved = db.get(WorkflowExecutionDB, execution_id)

                self.assertIsNotNone(saved)
                self.assertEqual(saved.status, "failed")
                self.assertIsNotNone(saved.error)
                self.assertIn("unsupported type", saved.error)
                self.assertIsNotNone(saved.completed_at)

                self.assertEqual(
                    saved.node_states["trigger-1"]["status"],
                    "completed",
                )
                self.assertEqual(
                    saved.node_states["unsupported-1"]["status"],
                    "failed",
                )

                self.assertIn(
                    "unsupported type",
                    saved.node_states["unsupported-1"]["error"],
                )

        finally:
            # Delete only records created by this test.
            with Session(test_engine) as db:
                executions = (
                    db.query(WorkflowExecutionDB)
                    .filter(
                        WorkflowExecutionDB.workflow_id == workflow_id
                    )
                    .all()
                )

                for execution in executions:
                    db.delete(execution)

                db.commit()

                workflow = db.get(WorkflowDB, workflow_id)
                if workflow is not None:
                    db.delete(workflow)
                    db.commit()


if __name__ == "__main__":
    unittest.main()