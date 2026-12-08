import unittest

from fastapi.testclient import TestClient

from backend.main import app


EXPECTED_TOOL_IDS = {
    "siem_search",
    "ip_reputation",
    "aws_api",
    "slack_api",
}


class ToolRegistryAPITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_list_tools_returns_all_registered_tools(self):
        response = self.client.get("/tools/")

        self.assertEqual(response.status_code, 200)

        tools = response.json()["tools"]
        returned_ids = {tool["id"] for tool in tools}

        self.assertEqual(returned_ids, EXPECTED_TOOL_IDS)

    def test_listed_tools_include_input_and_output_schemas(self):
        response = self.client.get("/tools/")

        self.assertEqual(response.status_code, 200)

        for tool in response.json()["tools"]:
            with self.subTest(tool_id=tool["id"]):
                self.assertIn("input_schema", tool)
                self.assertIn("output_schema", tool)
                self.assertEqual(tool["input_schema"]["type"], "object")
                self.assertEqual(tool["output_schema"]["type"], "object")

    def test_get_tool_returns_its_schema(self):
        response = self.client.get("/tools/ip_reputation")

        self.assertEqual(response.status_code, 200)

        tool = response.json()
        self.assertEqual(tool["id"], "ip_reputation")
        self.assertIn("ip_address", tool["input_schema"]["properties"])
        self.assertIn("risk_level", tool["output_schema"]["properties"])

    def test_get_missing_tool_returns_404(self):
        response = self.client.get("/tools/unknown_tool")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json()["detail"],
            "Tool 'unknown_tool' not found",
        )


if __name__ == "__main__":
    unittest.main()
