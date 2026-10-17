import unittest
import os
import json
import subprocess
import csv

class TestPhase1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

    def test_mcp_servers_json_exists_and_valid(self):
        mcp_path = os.path.join(self.base_dir, 'config', 'mcp_servers.json')
        self.assertTrue(os.path.exists(mcp_path), "mcp_servers.json does not exist")
        with open(mcp_path, 'r') as f:
            config = json.load(f)
            self.assertIn("mcpServers", config)
            self.assertIn("github", config["mcpServers"])
            self.assertIn("csv", config["mcpServers"])
            self.assertIn("@ishayoyo/excel-mcp", config["mcpServers"]["csv"]["args"])

    def test_env_example_exists(self):
        # Deprecated: We now use mcp_servers.json exclusively.
        pass

    def test_requirements_schema_exists_and_valid(self):
        schema_path = os.path.join(self.base_dir, 'config', 'ProjConfig', 'schemas', 'requirements_schema.json')
        self.assertTrue(os.path.exists(schema_path), "requirements_schema.json does not exist")
        with open(schema_path, 'r') as f:
            schema = json.load(f)
            self.assertIn("properties", schema)
            props = schema["properties"]
            self.assertIn("req_id", props)
            self.assertIn("creation_date", props)
            self.assertIn("last_modification_date", props)
            self.assertIn("comment", props)

    def test_traceability_schema_exists_and_valid(self):
        schema_path = os.path.join(self.base_dir, 'config', 'ProjConfig', 'schemas', 'traceability_schema.json')
        self.assertTrue(os.path.exists(schema_path), "traceability_schema.json does not exist")
        with open(schema_path, 'r') as f:
            schema = json.load(f)
            self.assertIn("properties", schema)
            self.assertIn("req_id", schema["properties"])

    def test_csv_files_headers(self):
        req_csv_path = os.path.join(self.base_dir, 'workspace', 'Requirements', 'requirements.csv')
        self.assertTrue(os.path.exists(req_csv_path))
        with open(req_csv_path, 'r') as f:
            reader = csv.reader(f)
            headers = next(reader)
            self.assertIn('req_id', headers)
            self.assertIn('creation_date', headers)
            self.assertIn('comment', headers)

        trace_csv_path = os.path.join(self.base_dir, 'workspace', 'Requirements', 'traceability_matrix.csv')
        self.assertTrue(os.path.exists(trace_csv_path))
        with open(trace_csv_path, 'r') as f:
            reader = csv.reader(f)
            headers = next(reader)
            self.assertIn('req_id', headers)
            self.assertIn('verification_status', headers)

    def test_orchestrator_agent_definition(self):
        agent_path = os.path.join(self.base_dir, 'agents', 'orchestrator_agent.md')
        self.assertTrue(os.path.exists(agent_path))
        with open(agent_path, 'r') as f:
            content = f.read()
            self.assertIn("[INFO]", content)
            self.assertIn("Execution Summary", content)

    def test_trigger_script_auto_mode(self):
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        self.assertTrue(os.access(trigger_path, os.X_OK), "run_orchestrator.py is not executable")
        
        # We need to temporarily set the token to bypass the missing token error
        env = os.environ.copy()
        env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
        
        result = subprocess.run([trigger_path, '--auto'], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Trigger Mode: AUTO", result.stdout)
        self.assertIn("Status: SUCCESS", result.stdout)

    def test_trigger_script_manual_mode(self):
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        
        env = os.environ.copy()
        env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
        
        result = subprocess.run([trigger_path, '--ticket', '42'], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Trigger Mode: MANUAL", result.stdout)
        self.assertIn("ticket #42", result.stdout)
        self.assertIn("Status: SUCCESS", result.stdout)

    def test_trigger_script_missing_token_failure(self):
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        mcp_path = os.path.join(self.base_dir, 'config', 'mcp_servers.json')
        
        # Backup existing config
        with open(mcp_path, 'r') as f:
            original_content = f.read()
            
        try:
            # Write bad configuration
            bad_config = json.loads(original_content)
            bad_config['mcpServers']['github']['env']['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'YOUR_GITHUB_PAT'
            with open(mcp_path, 'w') as f:
                json.dump(bad_config, f)
                
            result = subprocess.run([trigger_path, '--auto'], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Status: FAILED", result.stdout)
            self.assertIn("Missing GitHub credentials", result.stdout)
        finally:
            # Restore original configuration
            with open(mcp_path, 'w') as f:
                f.write(original_content)

    def test_auto_prioritization_scoring_and_selection(self):
        import sys
        sys.path.insert(0, os.path.join(self.base_dir, 'triggers'))
        import run_orchestrator

        completion_map = {
            1: {"total_reqs": 2, "verified_reqs": 0, "is_complete": False},
            2: {"total_reqs": 2, "verified_reqs": 2, "is_complete": True},
        }

        issue_completed = {
            "number": 2,
            "title": "Traffic light color update timer",
            "body": "Add timer for traffic light",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-10-10T15:39:04Z",
        }
        issue_pending = {
            "number": 1,
            "title": "Web Interface Requirements phase 1",
            "body": "Initial requirements draft for demo project",
            "labels": [{"name": "high"}],
            "created_at": "2026-10-10T11:00:17Z",
        }
        issue_critical_bug = {
            "number": 3,
            "title": "Critical crash when toggling rapid buttons",
            "body": "Security blocker defect in state handler",
            "labels": [{"name": "critical"}, {"name": "bug"}],
            "created_at": "2026-10-11T09:00:00Z",
        }

        s_completed = run_orchestrator.score_issue(issue_completed, completion_map)
        s_pending = run_orchestrator.score_issue(issue_pending, completion_map)
        s_critical = run_orchestrator.score_issue(issue_critical_bug, completion_map)

        # Completed ticket is heavily de-prioritized (< 0)
        self.assertLess(s_completed["score"], 0)
        self.assertTrue(s_completed["is_complete"])

        # Pending ticket outranks completed ticket
        self.assertGreater(s_pending["score"], s_completed["score"])
        self.assertFalse(s_pending["is_complete"])

        # Critical bug ticket outranks standard pending ticket
        self.assertGreater(s_critical["score"], s_pending["score"])

if __name__ == '__main__':
    unittest.main()

