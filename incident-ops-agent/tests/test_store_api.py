import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fastapi.testclient import TestClient
from incident_ops.engine import analyze
from incident_ops.fixtures import get_scenario
from incident_ops.store import Store, DecisionConflict
from incident_ops.api import create_app

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "runs.db"
        self.store = Store(self.path)

    def new_run(self, scenario="db-pool"):
        return self.store.create(analyze(get_scenario(scenario)))

    def test_create_persists_pending_report(self):
        run = self.new_run()
        self.assertEqual(Store(self.path).get(run["id"])["state"], "awaiting_approval")
        self.assertEqual(len(run["audit"]), 1)

    def test_approval_only_records_safe_simulation(self):
        run = self.new_run()
        result = self.store.decide(run["id"], "approve")
        self.assertEqual(result["state"], "simulated")
        self.assertEqual(result["simulation"]["action"], "scale_database_pool")
        self.assertTrue(result["simulation"]["dry_run"])
        self.assertEqual(len(result["audit"]), 2)

    def test_duplicate_approval_is_idempotent(self):
        run = self.new_run()
        first = self.store.decide(run["id"], "approve")
        second = self.store.decide(run["id"], "approve")
        self.assertEqual(first, second)
        self.assertEqual(len(second["audit"]), 2)

    def test_rejection_cannot_be_overridden(self):
        run = self.new_run()
        self.assertEqual(self.store.decide(run["id"], "reject")["state"], "rejected")
        with self.assertRaises(DecisionConflict):
            self.store.decide(run["id"], "approve")

    def test_inconclusive_report_cannot_be_approved(self):
        run = self.new_run("conflicting")
        with self.assertRaises(DecisionConflict):
            self.store.decide(run["id"], "approve")

    def test_concurrent_approval_has_only_one_transition(self):
        run = self.new_run()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.store.decide(run["id"], "approve"), range(4)))
        self.assertTrue(all(x == results[0] for x in results))
        self.assertEqual(len(results[0]["audit"]), 2)

    def test_invalid_decision_rejected(self):
        with self.assertRaises(ValueError):
            self.store.decide(self.new_run()["id"], "delete_database")

    def test_unknown_run_is_not_found(self):
        with self.assertRaises(KeyError):
            self.store.get("does-not-exist")

    def test_api_end_to_end_and_validation(self):
        with TestClient(create_app(self.path)) as client:
            self.assertEqual(client.get("/health").json()["status"], "ok")
            self.assertGreaterEqual(len(client.get("/api/scenarios").json()), 12)
            resp = client.post("/api/analyze", json={"case_id": "db-pool"})
            self.assertEqual(resp.status_code, 201)
            rid = resp.json()["id"]
            self.assertEqual(client.get(f"/api/runs/{rid}").json()["state"], "awaiting_approval")
            denied = client.post(f"/api/runs/{rid}/decision", json={"decision": "delete_database"})
            self.assertEqual(denied.status_code, 422)
            decision = client.post(f"/api/runs/{rid}/decision", json={"decision": "approve"})
            self.assertEqual(decision.json()["state"], "simulated")
            self.assertEqual(client.post(f"/api/runs/{rid}/decision", json={"decision": "reject"}).status_code, 409)
            self.assertEqual(client.post("/api/analyze", json={"case_id": "missing"}).status_code, 404)

    def test_analysis_rate_limit_bounds_optional_model_costs(self):
        with TestClient(create_app(self.path, analysis_limit=1)) as client:
            self.assertEqual(client.post("/api/analyze", json={"case_id":"db-pool"}).status_code, 201)
            self.assertEqual(client.post("/api/analyze", json={"case_id":"deployment"}).status_code, 429)
            self.assertEqual(len(client.get("/api/runs").json()), 1)

    def test_history_includes_saved_run(self):
        run = self.new_run()
        with TestClient(create_app(self.path)) as client:
            self.assertEqual(client.get("/api/runs").json()[0]["id"], run["id"])

    def test_dashboard_has_content_security_policy(self):
        with TestClient(create_app(self.path)) as client:
            page = client.get("/")
            self.assertEqual(page.status_code, 200)
            self.assertIn("script-src 'self'", page.headers["content-security-policy"])
            self.assertIn("Incident Ops", page.text)

    def test_api_schema_is_available_without_external_scripts(self):
        with TestClient(create_app(self.path)) as client:
            schema = client.get("/openapi.json")
            self.assertEqual(schema.status_code, 200)
            self.assertIn("/api/analyze", schema.json()["paths"])
            self.assertEqual(client.get("/docs").status_code, 404)

    def test_cross_origin_mutation_is_refused(self):
        with TestClient(create_app(self.path)) as client:
            response = client.post("/api/analyze", json={"case_id": "db-pool"}, headers={"Origin": "https://other.example"})
            self.assertEqual(response.status_code, 403)

if __name__ == "__main__":
    unittest.main()
