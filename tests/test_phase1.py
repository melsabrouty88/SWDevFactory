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
        env_example_path = os.path.join(self.base_dir, 'config', '.env.example')
        self.assertTrue(os.path.exists(env_example_path), "config/.env.example does not exist")
        with open(env_example_path, 'r', encoding='utf-8') as f:
            content = f.read()
        self.assertIn("GITHUB_PERSONAL_ACCESS_TOKEN=YOUR_GITHUB_PAT", content)
        self.assertIn("repo", content)
        self.assertIn("workflow", content)
        self.assertNotIn("ghp_", content)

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
        canonical_skills = [
            "orchestrator_agent",
            "requirement_agent",
            "architect_agent",
            "coding_agent",
            "unit_test_agent",
            "sw_test_agent",
        ]
        for skill in canonical_skills:
            skill_path = os.path.join(self.base_dir, '.agents', 'skills', skill, 'SKILL.md')
            self.assertTrue(os.path.exists(skill_path), f"Canonical skill missing: {skill_path}")

        self.assertFalse(
            os.path.exists(os.path.join(self.base_dir, 'agents')),
            "Duplicate legacy agents/ directory should be removed (G17)"
        )

        agent_path = os.path.join(self.base_dir, '.agents', 'skills', 'orchestrator_agent', 'SKILL.md')
        with open(agent_path, 'r', encoding='utf-8') as f:
            content = f.read()
            self.assertIn("[INFO]", content)
            self.assertIn("Execution Summary", content)

    def _create_mock_agy(self, tmpdir):
        mock_path = os.path.join(tmpdir, "mock_agy.py")
        with open(mock_path, "w", encoding="utf-8") as f:
            f.write(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "_ = sys.stdin.read()\n"
                "print('[INFO] Mock agy completed successfully.')\n"
            )
        os.chmod(mock_path, 0o755)
        return mock_path

    def test_trigger_script_auto_mode(self):
        import tempfile
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        self.assertTrue(os.access(trigger_path, os.X_OK), "run_orchestrator.py is not executable")

        with tempfile.TemporaryDirectory() as tmpdir:
            env = os.environ.copy()
            env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
            env['AGY_CLI_PATH'] = self._create_mock_agy(tmpdir)

            result = subprocess.run([trigger_path, '--auto'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn("Trigger Mode: AUTO", result.stdout)
            self.assertIn("Status: SUCCESS", result.stdout)

    def test_trigger_script_manual_mode(self):
        import tempfile
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')

        with tempfile.TemporaryDirectory() as tmpdir:
            env = os.environ.copy()
            env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
            env['AGY_CLI_PATH'] = self._create_mock_agy(tmpdir)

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

    def test_orchestrator_no_shell_or_skip_permissions(self):
        import sys
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        with open(trigger_path, 'r', encoding='utf-8') as f:
            source = f.read()

        self.assertNotIn("shell=True", source)
        self.assertIn("shell=False", source)
        self.assertNotIn('f\'echo "{safe_prompt}"', source)

        triggers_dir = os.path.join(self.base_dir, 'triggers')
        if triggers_dir not in sys.path:
            sys.path.insert(0, triggers_dir)
        import run_orchestrator

        self.assertEqual(
            run_orchestrator.build_agy_command("/usr/bin/agy"),
            ["/usr/bin/agy", "-p", "--sandbox"]
        )
        with self.assertRaises(ValueError):
            run_orchestrator.build_agy_command("/usr/bin/agy", ["--dangerously-skip-permissions"])

    def test_prompt_special_chars_passed_safely_without_shell(self):
        import sys
        import tempfile
        triggers_dir = os.path.join(self.base_dir, 'triggers')
        if triggers_dir not in sys.path:
            sys.path.insert(0, triggers_dir)
        import run_orchestrator

        with tempfile.TemporaryDirectory() as tmpdir:
            stub_path = os.path.join(tmpdir, "echo_stdin.py")
            with open(stub_path, "w", encoding="utf-8") as f:
                f.write("#!/usr/bin/env python3\nimport sys\nsys.stdout.write(sys.stdin.read())\n")
            os.chmod(stub_path, 0o755)

            payload = 'Test "quotes" $HOME `id` ; rm -rf / && echo pwned'
            cmd_args = run_orchestrator.build_agy_command(stub_path)
            proc = subprocess.run(cmd_args, input=payload, shell=False, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, payload)

    def test_trigger_script_fails_when_agy_missing(self):
        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        active_run_path = os.path.join(self.base_dir, 'logs', 'active_run.json')

        env = os.environ.copy()
        env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
        env['AGY_CLI_PATH'] = '/nonexistent/agy'

        result = subprocess.run([trigger_path, '--ticket', '42'], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Status: FAILED", result.stdout)
        self.assertNotIn("SIMULATED", result.stdout)

        with open(active_run_path, 'r', encoding='utf-8') as f:
            state = json.load(f)
        self.assertEqual(state.get("status"), "idle")
        self.assertEqual(state.get("last_result"), "FAILED")
        self.assertTrue(state.get("last_error"))

if __name__ == '__main__':
    unittest.main()

