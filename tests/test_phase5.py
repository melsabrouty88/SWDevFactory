import unittest
import os
import sys
import subprocess
import ast
import json
import tempfile
from datetime import datetime, timedelta, timezone

class TestPhase5Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        cls.app_path = os.path.join(cls.base_dir, 'dashboard', 'app.py')
        cls.scheduler_path = os.path.join(cls.base_dir, 'scripts', 'scheduler.py')

    def test_app_file_exists(self):
        self.assertTrue(os.path.exists(self.app_path), "Dashboard app.py is missing.")

    def test_app_syntax_and_imports(self):
        # Ensure the file is valid python syntax
        with open(self.app_path, 'r', encoding='utf-8') as f:
            source = f.read()
        
        try:
            tree = ast.parse(source)
        except SyntaxError as e:
            self.fail(f"Syntax error in app.py: {e}")

        # Check for required imports
        imports = [node.names[0].name for node in ast.walk(tree) if isinstance(node, ast.Import)]
        self.assertIn("streamlit", imports)
        self.assertIn("pandas", imports)
        self.assertIn("subprocess", imports)

    def test_ui_components_exist(self):
        with open(self.app_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Check for Job Control manual trigger logic
        self.assertIn("triggers', 'run_orchestrator.py'", content)
        self.assertTrue(
            "subprocess.Popen(" in content or "subprocess.run(" in content,
            "Manual trigger subprocess invocation missing in app.py"
        )
        self.assertIn("'--ticket', ticket_id.strip()", content)

        # Check for real Job Scheduler integration (no longer mocked)
        self.assertIn("job_scheduler.configure_schedule", content)
        self.assertIn("config', 'schedule.json'", content)
        self.assertNotIn("(Mocked)", content)

        # Check for Traceability View logic
        self.assertIn("pd.read_csv(req_csv_path)", content)
        self.assertIn("pd.merge(df_req, df_trace", content)
        self.assertIn("scripts', 'traceability_validator.py'", content)

        # Check for Logs logic (G4: active System Logs tab, last_run.log, scheduler.log, github_sync_errors.log)
        self.assertIn("with tab_logs:", content)
        self.assertNotIn("# with tab_logs:", content)
        self.assertIn("logs', 'last_run.log'", content)
        self.assertIn("logs', 'scheduler.log'", content)
        self.assertIn("logs', 'github_sync_errors.log'", content)
        self.assertIn("log_parser.analyze_log_content", content)
        self.assertNotIn("use_container_width", content)

    def test_system_logs_parsing_and_filtering(self):
        """Verify G4: Execution Summary parsing and error/warning log filtering."""
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import log_parser

        sample_log = (
            "[INFO] Starting run_orchestrator.py\n"
            "[WARNING] Falling back to local workspace CSVs to discover candidate issues.\n"
            "[WARN] GitHub Sync Error: Recorded PR spec locally in logs/pull_requests.json.\n"
            "[ERROR] Simulated subagent timeout during verification.\n"
            "\n"
            "Execution Summary:\n"
            "Status: SUCCESS (Handoff Complete)\n"
            "Trigger Mode: AUTO\n"
            "Processed Ticket: #1 (Traffic Light Demonstration Layout and Initialization)\n"
            "Feature Branch: factory/ticket-1\n"
            "Pull Request: factory/ticket-1 -> main [QUEUED_LOCAL] (https://github.com/example/pr)\n"
            "Errors: None\n"
            "Warnings: Ran in SIMULATED mode because 'agy' CLI was inaccessible.\n"
            "Next Steps: Pipeline completed natively by Antigravity.\n"
            "--- END AGENT LOG STREAM ---\n"
        )

        analysis = log_parser.analyze_log_content(sample_log)
        self.assertEqual(analysis["error_count"], 1)
        # 2 [WARN]/[WARNING] lines + 1 non-None "Warnings:" summary line = 3 warning lines
        self.assertEqual(analysis["warning_count"], 3)
        summary = analysis["summary"]
        self.assertTrue(summary["has_summary"])
        self.assertEqual(summary["status"], "SUCCESS (Handoff Complete)")
        self.assertEqual(summary["trigger_mode"], "AUTO")
        self.assertEqual(summary["feature_branch"], "factory/ticket-1")
        self.assertIn("QUEUED_LOCAL", summary["pull_request"])

        err_only = log_parser.filter_log_lines(sample_log, "Errors Only")
        self.assertIn("[ERROR] Simulated subagent timeout", err_only)
        self.assertNotIn("[INFO]", err_only)

        err_warn = log_parser.filter_log_lines(sample_log, "Errors & Warnings Only")
        self.assertIn("[WARNING] Falling back", err_warn)
        self.assertIn("[WARN] GitHub Sync Error", err_warn)
        self.assertIn("[ERROR] Simulated subagent timeout", err_warn)
        self.assertNotIn("[INFO] Starting", err_warn)

    def test_job_scheduler_persistence_and_execution(self):
        self.assertTrue(os.path.exists(self.scheduler_path), "scripts/scheduler.py is missing.")
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import scheduler

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, 'schedule.json')

            # 1. Configure and persist schedule
            saved = scheduler.configure_schedule("Every 4 hours", enabled=True, config_path=cfg_path)
            self.assertTrue(saved["enabled"])
            self.assertEqual(saved["interval_label"], "Every 4 hours")
            self.assertEqual(saved["interval_seconds"], 14400)
            self.assertIsNotNone(saved["next_run_at"])

            # 2. Reload from disk and verify persistence
            loaded = scheduler.load_schedule_config(config_path=cfg_path)
            self.assertTrue(loaded["enabled"])
            self.assertEqual(loaded["interval_seconds"], 14400)

            # 3. Verify due-time detection
            future_time = datetime.now(timezone.utc) + timedelta(hours=5)
            self.assertFalse(scheduler.is_schedule_due(loaded))
            self.assertTrue(scheduler.is_schedule_due(loaded, now=future_time))

            # 4. Verify CLI --once --force executes the auto-triage pipeline and records run metadata
            env = os.environ.copy()
            env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
            result = subprocess.run(
                [sys.executable, self.scheduler_path, '--once', '--force', '--config', cfg_path],
                env=env,
                capture_output=True,
                text=True
            )
            self.assertEqual(result.returncode, 0, f"Scheduler --once --force failed: {result.stdout} {result.stderr}")

            after_run = scheduler.load_schedule_config(config_path=cfg_path)
            self.assertEqual(after_run["last_status"], "SUCCESS")
            self.assertEqual(after_run["run_count"], 1)
            self.assertIsNotNone(after_run["last_run_at"])

            # 5. Verify scheduler.log was written with both configuration and execution events
            sched_log_file = os.path.join(tmpdir, 'scheduler.log')
            self.assertTrue(os.path.exists(sched_log_file))
            with open(sched_log_file, 'r', encoding='utf-8') as lf:
                sched_log_text = lf.read()
            self.assertIn("Schedule configured", sched_log_text)
            self.assertIn("completed successfully", sched_log_text)

    def test_manual_trigger_coexists_with_auto_schedule(self):
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import scheduler

        trigger_path = os.path.join(self.base_dir, 'triggers', 'run_orchestrator.py')
        active_run_path = os.path.join(self.base_dir, 'logs', 'active_run.json')

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, 'schedule.json')

            # 1. Enable Auto Schedule (Every 1 hour)
            sched_before = scheduler.configure_schedule("Every 1 hour", enabled=True, config_path=cfg_path)
            self.assertTrue(sched_before["enabled"])

            # 2. Run an Auto run first so prioritization_queue is populated in active_run.json
            env = os.environ.copy()
            env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
            subprocess.run([trigger_path, '--auto'], env=env, capture_output=True, text=True)

            # 3. Trigger a Manual run for ticket #2
            manual_res = subprocess.run([trigger_path, '--ticket', '2'], env=env, capture_output=True, text=True)
            self.assertEqual(manual_res.returncode, 0)

            # 4. Verify Auto Schedule configuration in schedule.json was NOT overwritten or disabled
            sched_after_manual = scheduler.load_schedule_config(config_path=cfg_path)
            self.assertTrue(sched_after_manual["enabled"])
            self.assertEqual(sched_after_manual["interval_label"], "Every 1 hour")
            self.assertEqual(sched_after_manual["next_run_at"], sched_before["next_run_at"])

            # 5. Verify active_run.json records the Manual run AND preserves the Auto prioritization_queue
            with open(active_run_path, 'r', encoding='utf-8') as f:
                run_state = json.load(f)
            self.assertEqual(run_state.get("last_mode"), "manual")
            self.assertEqual(run_state.get("last_ticket"), "2")
            self.assertTrue(len(run_state.get("prioritization_queue", [])) > 0)

            # 6. Simulate a Manual run currently in progress when Auto Schedule comes due:
            #    Verify Auto Run defers by 30s (instead of dropping the schedule or colliding)
            with open(active_run_path, 'w', encoding='utf-8') as f:
                json.dump({"status": "running", "mode": "manual", "ticket": "2"}, f)
            try:
                ran = scheduler.execute_scheduled_run(config_path=cfg_path)
                self.assertFalse(ran)
                deferred_cfg = scheduler.load_schedule_config(config_path=cfg_path)
                self.assertTrue(deferred_cfg["enabled"])
                self.assertIn("Deferred", deferred_cfg["last_status"])
            finally:
                with open(active_run_path, 'w', encoding='utf-8') as f:
                    json.dump(run_state, f)

    def test_requirements_txt(self):
        req_path = os.path.join(self.base_dir, 'dashboard', 'requirements.txt')
        self.assertTrue(os.path.exists(req_path))
        with open(req_path, 'r', encoding='utf-8') as f:
            content = f.read()
            self.assertIn("streamlit", content)
            self.assertIn("pandas", content)

if __name__ == '__main__':
    unittest.main()
