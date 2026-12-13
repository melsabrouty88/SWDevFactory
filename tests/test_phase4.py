import unittest
import os
import csv
import shutil
import subprocess
from datetime import datetime

class TestPhase4Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        cls.req_csv = os.path.join(cls.base_dir, 'workspace', 'Requirements', 'requirements.csv')
        cls.trace_csv = os.path.join(cls.base_dir, 'workspace', 'Requirements', 'traceability_matrix.csv')
        
        # Directories
        cls.arch_dir = os.path.join(cls.base_dir, 'workspace', 'Architecture')
        cls.code_dir = os.path.join(cls.base_dir, 'workspace', 'Code')
        cls.unit_test_dir = os.path.join(cls.base_dir, 'workspace', 'Tests', 'Unit')
        cls.e2e_test_dir = os.path.join(cls.base_dir, 'workspace', 'Tests', 'E2E')
        
        os.makedirs(cls.arch_dir, exist_ok=True)
        os.makedirs(cls.code_dir, exist_ok=True)
        os.makedirs(cls.e2e_test_dir, exist_ok=True)

        # Validator script path
        cls.validator_script = os.path.join(cls.base_dir, 'scripts', 'traceability_validator.py')

        # Backup original CSVs and PR manifest
        if os.path.exists(cls.req_csv):
            shutil.copyfile(cls.req_csv, cls.req_csv + '.bak')
        if os.path.exists(cls.trace_csv):
            shutil.copyfile(cls.trace_csv, cls.trace_csv + '.bak')
        cls.pr_manifest = os.path.join(cls.base_dir, 'logs', 'pull_requests.json')
        if os.path.exists(cls.pr_manifest):
            shutil.copyfile(cls.pr_manifest, cls.pr_manifest + '.bak')

        # Create mock physical files
        cls.arch_file = os.path.join(cls.arch_dir, 'req_p4_design.md')
        cls.code_file = os.path.join(cls.code_dir, 'p4_module.py')
        cls.unit_file = os.path.join(cls.unit_test_dir, 'test_p4_module.py')
        cls.e2e_file = os.path.join(cls.e2e_test_dir, 'test_p4_e2e.py')

        for f_path in [cls.arch_file, cls.code_file, cls.unit_file, cls.e2e_file]:
            with open(f_path, 'w') as f:
                f.write("# Mock Content\n# @req_id: REQ-P4\n")

        # Create mock CSV rows
        cls._setup_mock_data()

    @classmethod
    def _setup_mock_data(cls):
        new_req = {
            "req_id": "REQ-P4",
            "github_issue_id": 444,
            "title": "Phase 4 Validation",
            "description": "Validation test requirement",
            "acceptance_criteria": "Should validate correctly",
            "priority": "High",
            "status": "Tested",
            "creation_date": datetime.utcnow().isoformat() + "Z",
            "last_modification_date": datetime.utcnow().isoformat() + "Z",
            "comment": "Simulated E2E requirement"
        }
        # Assuming we clear the file to test isolation or append safely
        with open(cls.req_csv, 'a', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=new_req.keys())
            writer.writerow(new_req)

        new_trace = {
            "req_id": "REQ-P4",
            "architecture_doc_ref": "workspace/Architecture/req_p4_design.md",
            "source_code_files": "workspace/Code/p4_module.py",
            "unit_test_files": "workspace/Tests/Unit/test_p4_module.py",
            "sw_test_case_id": "workspace/Tests/E2E/test_p4_e2e.py",
            "verification_status": "Pass"
        }
        with open(cls.trace_csv, 'a', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=new_trace.keys())
            writer.writerow(new_trace)

    @classmethod
    def tearDownClass(cls):
        # Restore original CSVs and PR manifest
        if os.path.exists(cls.req_csv + '.bak'):
            shutil.move(cls.req_csv + '.bak', cls.req_csv)
        if os.path.exists(cls.trace_csv + '.bak'):
            shutil.move(cls.trace_csv + '.bak', cls.trace_csv)
        if os.path.exists(cls.pr_manifest + '.bak'):
            shutil.move(cls.pr_manifest + '.bak', cls.pr_manifest)
        elif os.path.exists(cls.pr_manifest):
            os.remove(cls.pr_manifest)

        # Cleanup generated physical files
        for f_path in [cls.arch_file, cls.code_file, cls.unit_file, cls.e2e_file]:
            if os.path.exists(f_path):
                os.remove(f_path)

    def test_sw_test_agent_definition(self):
        agent_path = os.path.join(self.base_dir, '.agents', 'skills', 'sw_test_agent', 'SKILL.md')
        self.assertTrue(os.path.exists(agent_path), "sw_test_agent SKILL.md is missing")
        with open(agent_path, 'r', encoding='utf-8') as f:
            content = f.read()
            self.assertIn("acceptance_criteria", content)
            self.assertIn("workspace/Tests/E2E/", content)
            self.assertIn("sw_test_case_id", content)
            self.assertIn("github_sync_errors.log", content)

    def test_traceability_validator_success(self):
        # Run validator against the perfectly mocked setup
        result = subprocess.run(['python3', self.validator_script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, f"Validator failed unexpectedly:\n{result.stderr}")
        self.assertIn("Traceability Validation PASSED", result.stdout)

    def test_traceability_validator_missing_file_failure(self):
        # Corrupt the state by removing the E2E test file
        os.remove(self.e2e_file)
        
        result = subprocess.run(['python3', self.validator_script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, "Validator should have failed due to missing file.")
        self.assertIn("SW (E2E) test files missing or invalid path", result.stderr)

        # Restore file for subsequent tests
        with open(self.e2e_file, 'w') as f:
            f.write("# Mock Content\n# @req_id: REQ-P4\n")

    def test_traceability_validator_status_failure(self):
        # Corrupt the state by changing status in CSV
        updated_rows = []
        with open(self.trace_csv, 'r') as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            for row in reader:
                if row['req_id'] == 'REQ-P4':
                    row['verification_status'] = 'Fail'
                updated_rows.append(row)
        
        with open(self.trace_csv, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(updated_rows)

        result = subprocess.run(['python3', self.validator_script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, "Validator should have failed due to Fail status.")
        self.assertIn("Verification status is not 'Pass'", result.stderr)

        # Restore original status
        for row in updated_rows:
            if row['req_id'] == 'REQ-P4':
                row['verification_status'] = 'Pass'
        with open(self.trace_csv, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(updated_rows)

    def test_bidirectional_traceability_checks(self):
        """Verify G8 & G7: Reverse traceability (orphaned matrix rows, unreferenced files, @req_id tags) and Sankey option builder."""
        import sys
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import traceability_validator

        # 1. Missing @req_id tag in source file should fail
        with open(self.code_file, 'w') as f:
            f.write("# Code without req_id tag\n")
        try:
            res_missing_tag = subprocess.run(['python3', self.validator_script], capture_output=True, text=True)
            self.assertEqual(res_missing_tag.returncode, 1)
            self.assertIn("Missing '@req_id: REQ-P4' annotation", res_missing_tag.stderr)
        finally:
            with open(self.code_file, 'w') as f:
                f.write("# Mock Content\n# @req_id: REQ-P4\n")

        # 2. Unreferenced source code file in workspace/Code/ should fail reverse traceability
        orphan_code = os.path.join(self.code_dir, 'orphan_unreferenced.py')
        with open(orphan_code, 'w') as f:
            f.write("# Unreferenced code file\n")
        try:
            res_orphan_file = subprocess.run(['python3', self.validator_script], capture_output=True, text=True)
            self.assertEqual(res_orphan_file.returncode, 1)
            self.assertIn("Unreferenced source code file", res_orphan_file.stderr)
            self.assertIn("orphan_unreferenced.py", res_orphan_file.stderr)
        finally:
            if os.path.exists(orphan_code):
                os.remove(orphan_code)

        # 3. Orphaned row in traceability_matrix.csv (no matching req_id in requirements.csv) should fail
        with open(self.trace_csv, 'r') as f:
            orig_trace_content = f.read()
        try:
            with open(self.trace_csv, 'a', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=[
                    "req_id", "architecture_doc_ref", "source_code_files",
                    "unit_test_files", "sw_test_case_id", "verification_status"
                ])
                writer.writerow({
                    "req_id": "REQ-ORPHAN-999",
                    "architecture_doc_ref": "workspace/Architecture/req_p4_design.md",
                    "source_code_files": "workspace/Code/p4_module.py",
                    "unit_test_files": "workspace/Tests/Unit/test_p4_module.py",
                    "sw_test_case_id": "workspace/Tests/E2E/test_p4_e2e.py",
                    "verification_status": "Pass"
                })
            res_orphan_row = subprocess.run(['python3', self.validator_script], capture_output=True, text=True)
            self.assertEqual(res_orphan_row.returncode, 1)
            self.assertIn("Orphaned row in traceability_matrix.csv", res_orphan_row.stderr)
        finally:
            with open(self.trace_csv, 'w') as f:
                f.write(orig_trace_content)

        # 4. Verify Sankey option generation (G7) and bidirectional validation API (G8)
        report = traceability_validator.run_bidirectional_validation(self.base_dir)
        self.assertTrue(report["passed"], f"Expected audit to pass: {report['errors']}")
        with open(self.req_csv, 'r', encoding='utf-8') as rf:
            req_rows = list(csv.DictReader(rf))
        with open(self.trace_csv, 'r', encoding='utf-8') as tf:
            trace_rows = list(csv.DictReader(tf))
        sankey_opt = traceability_validator.build_traceability_sankey_option(req_rows, trace_rows)
        self.assertIn("series", sankey_opt)
        self.assertEqual(sankey_opt["series"][0]["type"], "sankey")
        self.assertTrue(len(sankey_opt["series"][0]["data"]) > 0)
        self.assertTrue(len(sankey_opt["series"][0]["links"]) > 0)

    def test_pr_delivery_traceability_gate_pass(self):
        """Verify G3: PR creation succeeds on factory/ticket-<id> when traceability gate passes."""
        import sys
        import json
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import github_sync

        self.assertEqual(github_sync.get_feature_branch_name(444), "factory/ticket-444")
        pr_res = github_sync.create_pull_request(
            ticket_id=444,
            title="feat(ticket-444): Phase 4 Validation",
            base_branch="main",
            enforce_traceability_gate=True,
        )
        self.assertTrue(pr_res["success"])
        self.assertEqual(pr_res["head_branch"], "factory/ticket-444")
        self.assertEqual(pr_res["base_branch"], "main")
        self.assertTrue(pr_res["traceability_verified"])
        self.assertIn("REQ-P4", pr_res["body"])
        self.assertTrue(os.path.exists(self.pr_manifest))
        with open(self.pr_manifest, 'r', encoding='utf-8') as f:
            records = json.load(f)
        matching = [r for r in records if str(r.get("ticket_id")) == "444"]
        self.assertTrue(len(matching) >= 1)
        self.assertEqual(matching[0]["head_branch"], "factory/ticket-444")

    def test_pr_delivery_traceability_gate_rejected(self):
        """Verify G9: PR creation is strictly rejected when traceability_validator.py fails."""
        import sys
        scripts_dir = os.path.join(self.base_dir, 'scripts')
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import github_sync

        # Corrupt state by removing E2E test file so traceability validator fails
        os.remove(self.e2e_file)
        try:
            pr_res = github_sync.create_pull_request(
                ticket_id=444,
                title="feat(ticket-444): Should be rejected",
                base_branch="main",
                enforce_traceability_gate=True,
            )
            self.assertFalse(pr_res["success"])
            self.assertEqual(pr_res["status"], "REJECTED")
            self.assertFalse(pr_res["traceability_verified"])

            # Verify CLI also exits with non-zero code when traceability gate fails
            sync_script = os.path.join(self.base_dir, 'scripts', 'github_sync.py')
            cli_res = subprocess.run(
                ['python3', sync_script, '--ticket', '444', '--create-pr'],
                capture_output=True,
                text=True
            )
            self.assertNotEqual(cli_res.returncode, 0)
            self.assertIn("Traceability Gate FAILED", cli_res.stderr)
        finally:
            with open(self.e2e_file, 'w') as f:
                f.write("# Mock Content\n# @req_id: REQ-P4\n")

    def test_traceability_validator_run_tests_rejects_failing_test(self):
        """Verify R7: --run-tests executes mapped tests and rejects Pass claims when a test fails."""
        import sys
        with open(self.unit_file, 'w', encoding='utf-8') as f:
            f.write("# @req_id: REQ-P4\nimport sys\nsys.exit(1)\n")
        try:
            res = subprocess.run(
                [sys.executable, self.validator_script, '--run-tests'],
                capture_output=True,
                text=True
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("Live test execution failed", res.stderr)
        finally:
            with open(self.unit_file, 'w', encoding='utf-8') as f:
                f.write("# Mock Content\n# @req_id: REQ-P4\n")

    def test_traceability_validator_sync_status_and_drift(self):
        """Verify G16 & R7: Status drift is flagged and --sync-status aligns requirements.csv with live test results."""
        import sys
        with open(self.req_csv, 'r', encoding='utf-8') as f:
            orig_req_content = f.read()

        try:
            # Introduce status drift: REQ-P4 set to Pending while traceability_matrix.csv says Pass
            with open(self.req_csv, 'r', encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                fields = reader.fieldnames
                rows = list(reader)
            for row in rows:
                if row['req_id'] == 'REQ-P4':
                    row['status'] = 'Pending'
            with open(self.req_csv, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)

            drift_res = subprocess.run(
                [sys.executable, self.validator_script],
                capture_output=True,
                text=True
            )
            self.assertEqual(drift_res.returncode, 1)
            self.assertIn("Status drift", drift_res.stderr)

            sync_res = subprocess.run(
                [sys.executable, self.validator_script, '--run-tests', '--sync-status'],
                capture_output=True,
                text=True
            )
            self.assertEqual(sync_res.returncode, 0, f"Validator --run-tests --sync-status failed:\n{sync_res.stderr}")
            self.assertIn("Live test suites executed:", sync_res.stdout)

            with open(self.req_csv, 'r', encoding='utf-8', newline='') as f:
                synced_rows = {r['req_id']: r['status'] for r in csv.DictReader(f)}
            self.assertEqual(synced_rows.get('REQ-P4'), 'Tested')
        finally:
            with open(self.req_csv, 'w', encoding='utf-8') as f:
                f.write(orig_req_content)

    def test_workspace_test_dir_consolidated(self):
        """Verify G15: settings.json points to ./workspace/Tests and legacy workspace/Test is removed."""
        import json
        settings_path = os.path.join(self.base_dir, 'config', 'ProjConfig', 'settings.json')
        with open(settings_path, 'r', encoding='utf-8') as f:
            settings = json.load(f)
        self.assertEqual(settings.get('paths', {}).get('test_dir'), './workspace/Tests')
        self.assertTrue(os.path.isdir(os.path.join(self.base_dir, 'workspace', 'Tests')))
        self.assertFalse(os.path.exists(os.path.join(self.base_dir, 'workspace', 'Test')))

if __name__ == '__main__':
    unittest.main()
