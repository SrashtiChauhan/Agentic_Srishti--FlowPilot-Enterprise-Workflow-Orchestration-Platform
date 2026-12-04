
import unittest
import uuid

from dotenv import dotenv_values
from sqlalchemy import create_engine, select, func
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.database.models.workflow import WorkflowDB


TEST_DATABASE_URL = dotenv_values("backend/.env").get("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not configured")

test_url = make_url(TEST_DATABASE_URL)

if test_url.database != "agentic_srishti_test":
    raise RuntimeError(
        "Integration tests may only run against agentic_srishti_test"
    )

test_engine = create_engine(TEST_DATABASE_URL)


class WorkflowPostgresIntegrationTests(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        test_engine.dispose()
        super().tearDownClass()

    def test_workflow_create_read_update_delete_persists(self):
        workflow_id = str(uuid.uuid4())
        unique_name = f"Persistence Test {workflow_id[:8]}"

        workflow_data = {
            "id": workflow_id,
            "name": unique_name,
            "description": "Temporary PostgreSQL workflow integration test",
            "status": "Draft",
            "nodes": [
                {
                    "id": "trigger-1",
                    "type": "trigger",
                    "title": "Manual Trigger",
                    "position": {"x": 100, "y": 100},
                    "status": "idle",
                    "config": {"triggerType": "manual"},
                }
            ],
            "edges": [],
        }

        try:
            # Create the workflow.
            with Session(test_engine) as db:
                workflow = WorkflowDB(**workflow_data)
                db.add(workflow)
                db.commit()

            # Verify creation and JSON persistence in a new session.
            with Session(test_engine) as db:
                saved = db.get(WorkflowDB, workflow_id)

                self.assertIsNotNone(saved)
                self.assertEqual(saved.name, unique_name)
                self.assertEqual(saved.status, "Draft")
                self.assertEqual(saved.nodes, workflow_data["nodes"])
                self.assertEqual(saved.edges, [])

                # Update the existing workflow.
                saved.name = f"{unique_name} Updated"
                saved.status = "Active"
                saved.description = "Updated integration test"

                db.commit()

            # Verify the update and ensure no duplicate was created.
            with Session(test_engine) as db:
                updated = db.get(WorkflowDB, workflow_id)

                self.assertIsNotNone(updated)
                self.assertEqual(updated.name, f"{unique_name} Updated")
                self.assertEqual(updated.status, "Active")
                self.assertEqual(
                    updated.description,
                    "Updated integration test",
                )

                record_count = db.scalar(
                    select(func.count())
                    .select_from(WorkflowDB)
                    .where(WorkflowDB.id == workflow_id)
                )

                self.assertEqual(record_count, 1)

                # Delete the workflow.
                db.delete(updated)
                db.commit()

            # Verify deletion persisted.
            with Session(test_engine) as db:
                self.assertIsNone(db.get(WorkflowDB, workflow_id))

        finally:
            # Clean up only this test's uniquely generated record.
            with Session(test_engine) as db:
                remaining = db.get(WorkflowDB, workflow_id)

                if remaining is not None:
                    db.delete(remaining)
                    db.commit()


if __name__ == "__main__":
    unittest.main()
