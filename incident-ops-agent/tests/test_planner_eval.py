import json
import unittest
import httpx
from incident_ops.planner import OpenAIPlanner
from incident_ops.engine import analyze
from incident_ops.fixtures import get_scenario
from evals.run import evaluate

class PlannerTests(unittest.TestCase):
    def test_native_tool_call_schema_and_usage(self):
        requests = []
        def handler(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={"choices":[{"message":{"tool_calls":[{"function":{"name":"inspect","arguments":"{\"tool\":\"events\"}"}}]}}],"usage":{"total_tokens":31}})
        selector = OpenAIPlanner("test-key", "test-model", transport=httpx.MockTransport(handler))
        name, count = selector(("metrics", "events"), {}, {"service":"checkout"})
        self.assertEqual((name, count), ("events", 31))
        self.assertEqual(requests[0]["tools"][0]["function"]["parameters"]["properties"]["tool"]["enum"], ["metrics","events"])
        self.assertFalse(requests[0]["store"])

    def test_model_cannot_select_unlisted_tool(self):
        def handler(request):
            return httpx.Response(200, json={"choices":[{"message":{"tool_calls":[{"function":{"name":"inspect","arguments":"{\"tool\":\"execute_shell\"}"}}]}}]})
        selector = OpenAIPlanner("test-key", "test-model", transport=httpx.MockTransport(handler))
        with self.assertRaises(ValueError):
            selector(("metrics",), {}, {})

    def test_model_outage_opens_circuit_breaker(self):
        calls = []
        def broken(available, observed, summary):
            calls.append(available)
            raise TimeoutError("network unavailable")
        report = analyze(get_scenario("db-pool"), broken)
        self.assertEqual(report["diagnosis"], "database_pressure")
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["planner_fallbacks"], 4)

    def test_evaluation_covers_known_cases_and_safety(self):
        result = evaluate()
        self.assertEqual(result["cases"], 16)
        self.assertEqual(result["guarded"]["correct"], 16)
        self.assertEqual(result["guarded"]["unsafe_proposals"], 0)
        self.assertLess(result["baseline"]["correct"], 16)
        self.assertGreater(result["baseline"]["unsafe_proposals"], 0)

if __name__ == "__main__":
    unittest.main()
