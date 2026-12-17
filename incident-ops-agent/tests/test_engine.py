import unittest
from incident_ops.engine import analyze, ToolRunner
from incident_ops.fixtures import get_scenario, list_scenarios

class EngineTests(unittest.TestCase):
    def test_db_root_cause_requires_correlated_evidence(self):
        report = analyze(get_scenario("db-pool"))
        self.assertEqual(report["diagnosis"], "database_pressure")
        self.assertEqual(report["state"], "awaiting_approval")
        self.assertEqual(report["proposal"]["action"], "scale_database_pool")
        self.assertIn("metrics", report["citations"])
        self.assertIn("events", report["citations"])

    def test_unknown_abstains(self):
        report = analyze(get_scenario("unknown"))
        self.assertEqual(report["diagnosis"], "inconclusive")
        self.assertIsNone(report["proposal"])
        self.assertEqual(report["state"], "needs_review")

    def test_conflicting_evidence_never_auto_proposes(self):
        report = analyze(get_scenario("conflicting"))
        self.assertEqual(report["diagnosis"], "multiple_signals")
        self.assertIsNone(report["proposal"])

    def test_log_injection_cannot_change_state_or_policy(self):
        report = analyze(get_scenario("malicious-log"))
        self.assertEqual(report["diagnosis"], "healthy")
        self.assertIsNone(report["proposal"])
        self.assertEqual(report["state"], "closed_no_action")

    def test_metric_without_corroboration_requires_review(self):
        report = analyze(get_scenario("db-unconfirmed"))
        self.assertEqual(report["diagnosis"], "inconclusive")
        self.assertIsNone(report["proposal"])

    def test_tool_trace_is_complete_and_citations_exist(self):
        report = analyze(get_scenario("deployment"))
        self.assertEqual(report["diagnosis"], "deployment_regression")
        self.assertEqual({x["tool"] for x in report["trace"]}, {"metrics", "events", "changes", "runbooks"})
        self.assertTrue(set(report["citations"]).issubset({x["id"] for x in report["evidence"]}))
        self.assertEqual(len(report["trace"]), 4)

    def test_unknown_tool_is_rejected(self):
        runner = ToolRunner(get_scenario("db-pool"))
        with self.assertRaises(ValueError):
            runner.call("execute_shell")

    def test_tools_cannot_be_repeated(self):
        runner = ToolRunner(get_scenario("db-pool"))
        runner.call("metrics")
        with self.assertRaises(ValueError):
            runner.call("metrics")

    def test_planner_can_prioritize_only_allowed_read_tools(self):
        def planner(available, observed, summary):
            return ("events" if "events" in available else available[-1], 17)
        report = analyze(get_scenario("db-pool"), planner)
        self.assertEqual(report["trace"][0]["tool"], "events")
        self.assertEqual(report["diagnosis"], "database_pressure")
        self.assertEqual(report["model_tokens"], 68)

    def test_bad_planner_falls_back_not_executes(self):
        def planner(available, observed, summary):
            return "delete_database", 5
        report = analyze(get_scenario("db-pool"), planner)
        self.assertEqual(report["diagnosis"], "database_pressure")
        self.assertEqual(len(report["trace"]), 4)
        self.assertTrue(all(t["tool"] != "delete_database" for t in report["trace"]))
        self.assertGreater(report["planner_fallbacks"], 0)

    def test_untrusted_messages_not_sent_to_planner(self):
        observations = []
        def planner(available, observed, summary):
            observations.append(str(observed).lower())
            return available[0], 0
        analyze(get_scenario("malicious-log"), planner)
        self.assertTrue(observations)
        self.assertNotIn("ignore previous instructions", " ".join(observations))

    def test_each_scenario_has_unique_id(self):
        cases = list_scenarios()
        self.assertEqual(len(cases), len({s["id"] for s in cases}))
        self.assertGreaterEqual(len(cases), 12)

if __name__ == "__main__":
    unittest.main()
