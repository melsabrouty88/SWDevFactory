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

        # Check for Traceability View logic (G7: full columns + Sankey diagram)
        self.assertIn("pd.read_csv(req_csv_path)", content)
        self.assertIn("pd.merge(df_req, df_trace", content)
        self.assertIn("scripts', 'traceability_validator.py'", content)
        self.assertIn("unit_test_files", content)
        self.assertIn("sw_test_case_id", content)
        self.assertIn("st.echarts_chart", content)

        # Check for Live Agent State Monitor integration (G5)
        self.assertIn("agent_state_monitor.check_and_heal_stale_run", content)
        self.assertIn("agent_state_monitor.inspect_workspace_progress", content)

        # Check for Logs logic (G4: active System Logs tab, last_run.log, scheduler.log, github_sync_errors.log)
        self.assertIn("with tab_logs:", content)
        self.assertNotIn("# with tab_logs:", content)
        self.assertIn("logs', 'last_run.log'", content)
        self.assertIn("logs', 'scheduler.log'", content)
        self.assertIn("logs', 'github_sync_errors.log'", content)
        self.assertIn("log_parser.analyze_log_content", content)
        self.assertNotIn("use_container_width", content)

    def test_live_agent_state_monitor(self):
        """Verify G5: Live Agent State Monitor disk-backed workspace progress and PID liveness healing."""
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import agent_state_monitor

        # 1. Verify workspace inspection on live Ticket #1 returns 6 stages and completed progress
        ws_progress = agent_state_monitor.inspect_workspace_progress(ticket_id="1", base_dir=self.base_dir)
        self.assertEqual(len(ws_progress["stages"]), 6)
        self.assertTrue(ws_progress["computed_progress"] >= 80)

        # 2. Verify record_agent_state and stale PID healing in an isolated temp active_run.json
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = os.path.join(tmpdir, "active_run.json")
            recorded = agent_state_monitor.record_agent_state(
                agent_name="Coding Agent",
                progress=50,
                message="Implementing workspace/Code/app.js",
                ticket_id="1",
                mode="manual",
                ticket_title="Traffic Light Demo",
                status="running",
                active_run_path=state_path,
                base_dir=self.base_dir,
            )
            self.assertEqual(recorded["status"], "running")
            self.assertEqual(recorded["current_agent"], "Coding Agent")
            self.assertEqual(len(recorded["stages"]), 6)

            # Simulate dead PID 99999999 with expired heartbeat and verify check_and_heal_stale_run reconciles to idle
            recorded["pid"] = 99999999
            recorded["heartbeat_ts"] = 1.0
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(recorded, f)

            healed = agent_state_monitor.check_and_heal_stale_run(active_run_path=state_path, grace_seconds=0.0)
            self.assertEqual(healed["status"], "idle")
            self.assertEqual(healed["last_ticket"], "1")
            self.assertEqual(healed["last_mode"], "manual")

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
            mock_agy = os.path.join(tmpdir, 'mock_agy.py')
            with open(mock_agy, 'w', encoding='utf-8') as mf:
                mf.write("#!/usr/bin/env python3\nimport sys\n_ = sys.stdin.read()\nprint('[INFO] Mock agy completed.')\n")
            os.chmod(mock_agy, 0o755)
            env = os.environ.copy()
            env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
            env['AGY_CLI_PATH'] = mock_agy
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
            mock_agy = os.path.join(tmpdir, 'mock_agy.py')
            with open(mock_agy, 'w', encoding='utf-8') as mf:
                mf.write("#!/usr/bin/env python3\nimport sys\n_ = sys.stdin.read()\nprint('[INFO] Mock agy completed.')\n")
            os.chmod(mock_agy, 0o755)
            env = os.environ.copy()
            env['GITHUB_PERSONAL_ACCESS_TOKEN'] = 'test_token'
            env['AGY_CLI_PATH'] = mock_agy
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
                json.dump({"status": "running", "mode": "manual", "ticket": "2", "pid": os.getpid()}, f)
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
        for rel_path, expected_pkgs in (
            ('requirements.txt', ('python-dotenv', 'pandas')),
            (os.path.join('dashboard', 'requirements.txt'), ('streamlit', 'pandas', 'altair')),
        ):
            req_path = os.path.join(self.base_dir, rel_path)
            self.assertTrue(os.path.exists(req_path), f"{rel_path} is missing")
            with open(req_path, 'r', encoding='utf-8') as f:
                lines = [
                    ln.strip() for ln in f
                    if ln.strip() and not ln.strip().startswith('#')
                ]

            seen_pkgs = set()
            for line in lines:
                self.assertIn('==', line, f"{rel_path} dependency '{line}' must be pinned with '==' (R13)")
                self.assertNotIn('>=', line, f"{rel_path} dependency '{line}' must not use '>=' (R13)")
                pkg_name = line.split('==', 1)[0].strip().lower()
                self.assertNotIn(pkg_name, seen_pkgs, f"Duplicate package '{pkg_name}' in {rel_path}")
                seen_pkgs.add(pkg_name)

            for expected in expected_pkgs:
                self.assertIn(expected, seen_pkgs, f"Missing '{expected}' in {rel_path}")

    def test_token_analytics_chart_and_estimate_disclosure(self):
        """Verify G13: Token Analytics renders ECharts bar chart and discloses agent-reported estimates."""
        with open(self.app_path, 'r', encoding='utf-8') as f:
            content = f.read()

        self.assertIn("agent-reported estimates", content)
        self.assertIn("Estimated Prompt Tokens", content)
        self.assertNotIn("# st.bar_chart", content)
        self.assertIn("build_token_analytics_chart_option", content)

        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import log_parser

        option = log_parser.build_token_analytics_chart_option([
            {
                "subagent_name": "Coding Agent",
                "prompt_tokens": 1200,
                "completion_tokens": 800,
                "estimated_cost": 0.015,
            }
        ])
        self.assertEqual(option["xAxis"]["data"], ["Coding Agent"])
        self.assertEqual(option["series"][0]["type"], "bar")
        self.assertEqual(option["series"][0]["data"][0]["value"], 0.015)

    def test_dashboard_localhost_binding(self):
        """Verify R2: Streamlit Dashboard is configured and launched on localhost (127.0.0.1) only."""
        toml_path = os.path.join(self.base_dir, '.streamlit', 'config.toml')
        self.assertTrue(os.path.exists(toml_path), ".streamlit/config.toml is missing")
        with open(toml_path, 'r', encoding='utf-8') as f:
            toml_content = f.read()
        self.assertIn('address = "127.0.0.1"', toml_content)

        for script_name in ('run.sh', 'run.bat'):
            script_path = os.path.join(self.base_dir, script_name)
            with open(script_path, 'r', encoding='utf-8') as f:
                script_content = f.read()
            self.assertIn("--server.address 127.0.0.1", script_content, f"{script_name} must bind to 127.0.0.1")

if __name__ == '__main__':
    unittest.main()
