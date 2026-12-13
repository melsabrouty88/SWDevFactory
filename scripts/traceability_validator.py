#!/usr/bin/env python3
"""
Bidirectional Traceability Engine & Schema Validator (G8, G9, G12, R11).

Enforces strict forward and reverse traceability across:
  Requirements (requirements.csv)
    <-> Traceability Matrix (traceability_matrix.csv)
    <-> Architecture Blueprints (workspace/Architecture/*.md)
    <-> Source Code Files & @req_id Annotations (workspace/Code/*)
    <-> Unit & E2E Test Files (workspace/Tests/*)
"""

import argparse
import os
import re
import subprocess
import sys
import csv
import json
from datetime import datetime, timezone

REQ_ID_TAG_PATTERN = re.compile(r"@req_id\s*:\s*([^\n\r*/]+)", re.IGNORECASE)
REQ_TOKEN_PATTERN = re.compile(r"\b(REQ-[A-Za-z0-9_-]+)\b")


def load_settings(base_dir):
    settings_path = os.path.join(base_dir, 'config', 'ProjConfig', 'settings.json')
    if not os.path.exists(settings_path):
        print(f"Error: settings.json not found at {settings_path}", file=sys.stderr)
        sys.exit(1)
    with open(settings_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def is_safe_workspace_path(base_dir, rel_path):
    """Ensures a relative path stays inside base_dir/workspace and does not traverse upward (R11)."""
    if not rel_path or os.path.isabs(rel_path):
        return False
    workspace_root = os.path.realpath(os.path.join(base_dir, 'workspace'))
    resolved = os.path.realpath(os.path.join(base_dir, rel_path.strip()))
    return resolved == workspace_root or resolved.startswith(workspace_root + os.sep)


def split_paths(file_path_str):
    """Splits a comma-separated path cell into normalized relative paths."""
    if not file_path_str:
        return []
    return [p.strip().replace("\\", "/") for p in file_path_str.split(',') if p.strip()]


def validate_file_exists(base_dir, file_path_str):
    """Verifies that all comma-separated paths are confined to workspace/ and exist on disk."""
    paths = split_paths(file_path_str)
    if not paths:
        return False
    for p in paths:
        if not is_safe_workspace_path(base_dir, p):
            return False
        full_path = os.path.join(base_dir, p)
        if not os.path.isfile(full_path):
            return False
    return True


def validate_csv_schemas(base_dir, req_fieldnames, trace_fieldnames):
    """Validates CSV column headers against config/ProjConfig/schemas/*.json (G12, R11)."""
    errors = []
    req_schema_path = os.path.join(base_dir, 'config', 'ProjConfig', 'schemas', 'requirements_schema.json')
    trace_schema_path = os.path.join(base_dir, 'config', 'ProjConfig', 'schemas', 'traceability_schema.json')

    if os.path.exists(req_schema_path):
        try:
            with open(req_schema_path, 'r', encoding='utf-8') as f:
                req_schema = json.load(f)
            expected_req_cols = [c["name"] for c in req_schema.get("columns", []) if c.get("required")]
            missing = [c for c in expected_req_cols if c not in (req_fieldnames or [])]
            if missing:
                errors.append(f"[Schema] requirements.csv missing required columns: {missing}")
        except Exception as e:
            errors.append(f"[Schema] Failed to validate requirements_schema.json: {e}")

    if os.path.exists(trace_schema_path):
        try:
            with open(trace_schema_path, 'r', encoding='utf-8') as f:
                trace_schema = json.load(f)
            expected_trace_cols = [c["name"] for c in trace_schema.get("columns", []) if c.get("required")]
            missing = [c for c in expected_trace_cols if c not in (trace_fieldnames or [])]
            if missing:
                errors.append(f"[Schema] traceability_matrix.csv missing required columns: {missing}")
        except Exception as e:
            errors.append(f"[Schema] Failed to validate traceability_schema.json: {e}")

    return errors


def extract_req_ids_from_file(full_path):
    """Extracts all REQ-* identifiers referenced in `@req_id:` annotations within a source file."""
    found_ids = set()
    if not os.path.isfile(full_path):
        return found_ids
    try:
        with open(full_path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
        for match in REQ_ID_TAG_PATTERN.finditer(content):
            tag_body = match.group(1)
            for token in REQ_TOKEN_PATTERN.findall(tag_body):
                found_ids.add(token.strip())
    except Exception:
        pass
    return found_ids


def _is_test_case_filename(filename):
    """Returns True if filename matches unit/E2E test case naming conventions (excluding runner helpers)."""
    lower = filename.lower()
    if lower.startswith(".") or lower.endswith((".pyc", ".bak", ".md", ".json")):
        return False
    return (
        lower.startswith("test_")
        or ".test." in lower
        or ".spec." in lower
        or ".cy." in lower
    )


def discover_unreferenced_workspace_files(base_dir, referenced_arch, referenced_code, referenced_tests, test_dir=None):
    """
    Scans workspace/Architecture, workspace/Code, and configured test_dir (default: workspace/Tests)
    to detect orphaned/unreferenced physical files (G8, G15).
    """
    unreferenced = []

    # 1. Check Architecture blueprints (*.md in workspace/Architecture)
    arch_dir = os.path.join(base_dir, 'workspace', 'Architecture')
    if os.path.isdir(arch_dir):
        for root, dirs, files in os.walk(arch_dir):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__pycache__']
            for fname in files:
                if fname.startswith('.') or not fname.endswith('.md'):
                    continue
                rel = os.path.relpath(os.path.join(root, fname), base_dir).replace("\\", "/")
                if rel not in referenced_arch:
                    unreferenced.append(f"[Reverse Traceability] Unreferenced architecture document on disk: '{rel}'")

    # 2. Check Source Code files in workspace/Code
    code_dir = os.path.join(base_dir, 'workspace', 'Code')
    if os.path.isdir(code_dir):
        for root, dirs, files in os.walk(code_dir):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules')]
            for fname in files:
                if fname.startswith('.') or fname.endswith(('.pyc', '.bak')):
                    continue
                rel = os.path.relpath(os.path.join(root, fname), base_dir).replace("\\", "/")
                if rel not in referenced_code:
                    unreferenced.append(f"[Reverse Traceability] Unreferenced source code file on disk: '{rel}'")

    # 3. Check Test Case files in configured test_dir (defaults to workspace/Tests)
    configured_test_rel = (test_dir or os.path.join('workspace', 'Tests')).strip()
    t_dir = configured_test_rel if os.path.isabs(configured_test_rel) else os.path.join(base_dir, configured_test_rel)
    if os.path.isdir(t_dir):
        for root, dirs, files in os.walk(t_dir):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'node_modules')]
            for fname in files:
                if not _is_test_case_filename(fname):
                    continue
                rel = os.path.relpath(os.path.join(root, fname), base_dir).replace("\\", "/")
                if rel not in referenced_tests:
                    unreferenced.append(f"[Reverse Traceability] Unreferenced test file on disk: '{rel}'")

    return sorted(unreferenced)


def build_traceability_sankey_option(reqs_rows, traces_rows):
    """
    Builds an Apache ECharts Sankey option dict linking:
      Ticket #ID -> Requirement ID -> Architecture Doc -> Source Code -> Unit Test -> E2E Test
    for rendering in the Streamlit Dashboard (G7).
    """
    traces_by_req = {r.get("req_id", "").strip(): r for r in traces_rows if r.get("req_id")}
    nodes_set = set()
    links_map = {}

    def add_link(src, tgt, weight=1):
        if not src or not tgt or src == tgt:
            return
        nodes_set.add(src)
        nodes_set.add(tgt)
        links_map[(src, tgt)] = links_map.get((src, tgt), 0) + weight

    for req in reqs_rows:
        req_id = (req.get("req_id") or "").strip()
        if not req_id:
            continue
        issue_id = (str(req.get("github_issue_id") or "?")).strip()
        ticket_node = f"Ticket #{issue_id}"
        req_node = req_id
        add_link(ticket_node, req_node, 1)

        t_row = traces_by_req.get(req_id, {})
        arch_paths = split_paths(t_row.get("architecture_doc_ref", ""))
        code_paths = split_paths(t_row.get("source_code_files", ""))
        unit_paths = split_paths(t_row.get("unit_test_files", ""))
        e2e_paths = split_paths(t_row.get("sw_test_case_id", ""))

        arch_nodes = [f"Arch: {os.path.basename(p)}" for p in arch_paths] or ["Arch: Pending"]
        code_nodes = [f"Code: {os.path.basename(p)}" for p in code_paths] or ["Code: Pending"]
        unit_nodes = [f"Unit: {os.path.basename(p)}" for p in unit_paths] or ["Unit: Pending"]
        e2e_nodes = [f"E2E: {os.path.basename(p)}" for p in e2e_paths] or ["E2E: Pending"]

        for a_node in arch_nodes:
            add_link(req_node, a_node, 1)
            for c_node in code_nodes:
                add_link(a_node, c_node, 1)
        for c_node in code_nodes:
            for u_node in unit_nodes:
                add_link(c_node, u_node, 1)
        for u_node in unit_nodes:
            for e_node in e2e_nodes:
                add_link(u_node, e_node, 1)

    nodes = [{"name": n} for n in sorted(nodes_set)]
    links = [{"source": s, "target": t, "value": v} for (s, t), v in links_map.items()]

    return {
        "tooltip": {"trigger": "item", "triggerOn": "mousemove"},
        "series": [
            {
                "type": "sankey",
                "emphasis": {"focus": "adjacency"},
                "nodeAlign": "left",
                "data": nodes,
                "links": links,
                "lineStyle": {"color": "gradient", "curveness": 0.5},
            }
        ],
    }


def execute_test_file(base_dir, rel_path, cache, timeout=60):
    """
    Executes a unit or E2E test artifact on disk and returns (passed, detail) (R7).
    Caches results by command tuple so shared test runners execute once per validation run.
    """
    if not is_safe_workspace_path(base_dir, rel_path):
        return False, f"Unsafe test path outside workspace: '{rel_path}'"

    full_path = os.path.realpath(os.path.join(base_dir, rel_path.strip()))
    if not os.path.isfile(full_path):
        return False, f"Test file not found: '{rel_path}'"

    lower = rel_path.lower()
    if lower.endswith('.py'):
        cmd = [sys.executable, full_path]
    elif lower.endswith('.cy.js'):
        e2e_runner = os.path.join(base_dir, 'workspace', 'Tests', 'E2E', 'run_e2e_tests.js')
        if os.path.isfile(e2e_runner):
            cmd = ['node', e2e_runner]
        else:
            cmd = ['node', full_path]
    elif lower.endswith('.js'):
        cmd = ['node', full_path]
    else:
        return False, f"Unsupported test file extension for '{rel_path}'"

    cache_key = tuple(cmd)
    if cache_key not in cache:
        try:
            proc = subprocess.run(
                cmd,
                cwd=base_dir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            snippet = combined.splitlines()[-1] if combined else f"exit code {proc.returncode}"
            cache[cache_key] = (proc.returncode == 0, snippet)
        except subprocess.TimeoutExpired:
            cache[cache_key] = (False, f"timed out after {timeout}s")
        except Exception as exc:
            cache[cache_key] = (False, str(exc))

    passed, detail = cache[cache_key]
    return passed, f"{rel_path}: {detail}"


def sync_csv_statuses(req_csv_path, trace_csv_path, req_pass_map):
    """
    Atomically synchronizes verification_status in traceability_matrix.csv and
    status ('Tested' vs 'In Progress') in requirements.csv (R7, G16).
    """
    now_iso = datetime.now(timezone.utc).isoformat()

    with open(trace_csv_path, 'r', encoding='utf-8', newline='') as f:
        trace_reader = csv.DictReader(f)
        trace_fields = trace_reader.fieldnames or []
        trace_rows = list(trace_reader)

    for row in trace_rows:
        r_id = (row.get('req_id') or '').strip()
        if r_id in req_pass_map:
            row['verification_status'] = 'Pass' if req_pass_map[r_id] else 'Fail'

    trace_tmp = f"{trace_csv_path}.tmp"
    with open(trace_tmp, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=trace_fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(trace_rows)
    os.replace(trace_tmp, trace_csv_path)

    with open(req_csv_path, 'r', encoding='utf-8', newline='') as f:
        req_reader = csv.DictReader(f)
        req_fields = req_reader.fieldnames or []
        req_rows = list(req_reader)

    for row in req_rows:
        r_id = (row.get('req_id') or '').strip()
        if r_id in req_pass_map:
            new_status = 'Tested' if req_pass_map[r_id] else 'In Progress'
            if (row.get('status') or '').strip() != new_status:
                row['status'] = new_status
                if 'last_modification_date' in req_fields:
                    row['last_modification_date'] = now_iso

    req_tmp = f"{req_csv_path}.tmp"
    with open(req_tmp, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=req_fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(req_rows)
    os.replace(req_tmp, req_csv_path)


def run_bidirectional_validation(
    base_dir=None,
    check_unreferenced_files=True,
    check_req_id_tags=True,
    run_tests=False,
    sync_status=False,
):
    """
    Executes forward, reverse, schema, @req_id tag, and optional live-test validation.
    Returns:
        dict: {
            "passed": bool,
            "errors": list[str],
            "req_count": int,
            "trace_count": int,
            "annotated_reqs": list[str],
            "referenced_files_count": int,
            "tests_executed": int
        }
    """
    if base_dir is None:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    settings = load_settings(base_dir)

    req_csv_path = os.path.join(base_dir, settings['paths']['requirements_csv'])
    trace_csv_path = os.path.join(base_dir, settings['paths']['traceability_csv'])

    if not os.path.exists(req_csv_path) or not os.path.exists(trace_csv_path):
        return {
            "passed": False,
            "errors": ["CSV data stores not found."],
            "req_count": 0,
            "trace_count": 0,
            "annotated_reqs": [],
            "referenced_files_count": 0,
            "tests_executed": 0,
        }

    errors = []

    # 1. Load Requirements & check for duplicates (R11)
    reqs = {}
    with open(req_csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        req_fieldnames = reader.fieldnames or []
        for idx, row in enumerate(reader, start=2):
            req_id = (row.get('req_id') or '').strip()
            if not req_id:
                errors.append(f"[requirements.csv:L{idx}] Missing req_id value")
                continue
            if req_id in reqs:
                errors.append(f"[{req_id}] Duplicate req_id row detected in requirements.csv")
            reqs[req_id] = row

    # 2. Load Traceability Matrix & check for duplicates (R11)
    traces = {}
    with open(trace_csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        trace_fieldnames = reader.fieldnames or []
        for idx, row in enumerate(reader, start=2):
            req_id = (row.get('req_id') or '').strip()
            if not req_id:
                errors.append(f"[traceability_matrix.csv:L{idx}] Missing req_id value")
                continue
            if req_id in traces:
                errors.append(f"[{req_id}] Duplicate req_id row detected in traceability_matrix.csv")
            traces[req_id] = row

    # 3. Validate CSV Schemas (G12)
    errors.extend(validate_csv_schemas(base_dir, req_fieldnames, trace_fieldnames))

    referenced_arch = set()
    referenced_code = set()
    referenced_tests = set()
    annotated_reqs = set()
    req_pass_map = {}
    test_cache = {}

    # 4. Forward Traceability Rules (Requirement -> Artifacts -> Live Tests)
    for req_id, req_data in reqs.items():
        if req_id not in traces:
            errors.append(f"[{req_id}] Missing from traceability_matrix.csv")
            req_pass_map[req_id] = False
            continue

        trace = traces[req_id]
        arch_ref = trace.get('architecture_doc_ref')
        code_ref = trace.get('source_code_files')
        unit_ref = trace.get('unit_test_files')
        e2e_ref = trace.get('sw_test_case_id')

        for p in split_paths(arch_ref):
            referenced_arch.add(p)
        for p in split_paths(code_ref):
            referenced_code.add(p)
        for p in split_paths(unit_ref):
            referenced_tests.add(p)
        for p in split_paths(e2e_ref):
            referenced_tests.add(p)

        req_ok = True

        # Rule 2: Architecture Coverage
        if not arch_ref or not validate_file_exists(base_dir, arch_ref):
            errors.append(f"[{req_id}] Architecture document missing or invalid path: '{arch_ref}'")
            req_ok = False

        # Rule 3: Code Coverage
        code_exists = bool(code_ref) and validate_file_exists(base_dir, code_ref)
        if not code_exists:
            errors.append(f"[{req_id}] Source code files missing or invalid path: '{code_ref}'")
            req_ok = False
        elif check_req_id_tags:
            # Rule 3b (G8): Verify @req_id tag presence in at least one mapped source file
            found_in_mapped_code = False
            for p in split_paths(code_ref):
                full_code_path = os.path.join(base_dir, p)
                file_req_ids = extract_req_ids_from_file(full_code_path)
                if req_id in file_req_ids:
                    found_in_mapped_code = True
                    annotated_reqs.add(req_id)
                    break
            if not found_in_mapped_code:
                errors.append(
                    f"[{req_id}] Missing '@req_id: {req_id}' annotation in mapped source code files: '{code_ref}'"
                )
                req_ok = False

        # Rule 4: Test Coverage
        unit_exists = bool(unit_ref) and validate_file_exists(base_dir, unit_ref)
        if not unit_exists:
            errors.append(f"[{req_id}] Unit test files missing or invalid path: '{unit_ref}'")
            req_ok = False

        e2e_exists = bool(e2e_ref) and validate_file_exists(base_dir, e2e_ref)
        if not e2e_exists:
            errors.append(f"[{req_id}] SW (E2E) test files missing or invalid path: '{e2e_ref}'")
            req_ok = False

        # Rule 4b (R7): Live Test Execution (--run-tests)
        if run_tests:
            for p in split_paths(unit_ref) + split_paths(e2e_ref):
                if is_safe_workspace_path(base_dir, p) and os.path.isfile(os.path.join(base_dir, p)):
                    test_passed, test_detail = execute_test_file(base_dir, p, test_cache)
                    if not test_passed:
                        errors.append(f"[{req_id}] Live test execution failed: {test_detail}")
                        req_ok = False
            req_pass_map[req_id] = req_ok
        else:
            req_pass_map[req_id] = req_ok and (trace.get('verification_status') == "Pass")

    # 4c. Optional CSV Status Synchronization (--sync-status) (R7, G16)
    if sync_status:
        sync_csv_statuses(req_csv_path, trace_csv_path, req_pass_map)
        for req_id, passed_flag in req_pass_map.items():
            if req_id in traces:
                traces[req_id]['verification_status'] = 'Pass' if passed_flag else 'Fail'
            if req_id in reqs:
                reqs[req_id]['status'] = 'Tested' if passed_flag else 'In Progress'

    # 4d. Rule 5: Verification Status & Requirements Status Lifecycle Consistency (G16)
    for req_id, req_data in reqs.items():
        if req_id not in traces:
            continue
        trace = traces[req_id]
        verif_status = trace.get('verification_status')
        if verif_status != "Pass":
            errors.append(f"[{req_id}] Verification status is not 'Pass' (Current: '{verif_status}')")
        elif (req_data.get('status') or '').strip() != "Tested":
            errors.append(
                f"[{req_id}] Status drift: traceability_matrix.csv is 'Pass' "
                f"but requirements.csv status is '{req_data.get('status')}' (expected 'Tested')"
            )

    # 5. Reverse Traceability Rules (G8)
    # 5a: Orphaned rows in traceability_matrix.csv (req_id not in requirements.csv)
    for trace_req_id in traces:
        if trace_req_id not in reqs:
            errors.append(
                f"[{trace_req_id}] Orphaned row in traceability_matrix.csv (requirement does not exist in requirements.csv)"
            )

    # 5b: Dangling @req_id tags in mapped source files referencing non-existent requirements
    if check_req_id_tags:
        for p in sorted(referenced_code):
            full_code_path = os.path.join(base_dir, p)
            if os.path.isfile(full_code_path):
                for tag_req_id in sorted(extract_req_ids_from_file(full_code_path)):
                    if tag_req_id not in reqs:
                        errors.append(
                            f"[{tag_req_id}] Dangling @req_id annotation in '{p}' (not found in requirements.csv)"
                        )

    # 5c: Unreferenced physical files in workspace/Architecture, workspace/Code, and configured test_dir
    if check_unreferenced_files:
        configured_test_dir = settings.get('paths', {}).get('test_dir', './workspace/Tests')
        errors.extend(
            discover_unreferenced_workspace_files(
                base_dir, referenced_arch, referenced_code, referenced_tests, test_dir=configured_test_dir
            )
        )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "req_count": len(reqs),
        "trace_count": len(traces),
        "annotated_reqs": sorted(annotated_reqs),
        "referenced_files_count": len(referenced_arch) + len(referenced_code) + len(referenced_tests),
        "tests_executed": len(test_cache),
    }


def main():
    parser = argparse.ArgumentParser(description="Bidirectional Traceability Engine & Schema Validator.")
    parser.add_argument(
        "--run-tests",
        action="store_true",
        help="Execute mapped unit and E2E tests and prove verification_status via real exit codes (R7).",
    )
    parser.add_argument(
        "--sync-status",
        action="store_true",
        help="Synchronize traceability_matrix.csv verification_status and requirements.csv status atomically (G16).",
    )
    args = parser.parse_args()

    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    result = run_bidirectional_validation(
        base_dir=base_dir,
        run_tests=args.run_tests,
        sync_status=args.sync_status,
    )

    if not result["passed"]:
        print("=== Traceability Validation FAILED ===", file=sys.stderr)
        for err in result["errors"]:
            print(f"- {err}", file=sys.stderr)
        sys.exit(1)

    print("=== Traceability Validation PASSED ===")
    extra = f" | Live test suites executed: {result['tests_executed']}" if args.run_tests else ""
    print(
        f"All {result['req_count']} requirements are bidirectionally mapped, "
        f"@req_id-annotated ({len(result['annotated_reqs'])}/{result['req_count']}), "
        f"implemented, and tested across {result['referenced_files_count']} workspace artifacts{extra}."
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
