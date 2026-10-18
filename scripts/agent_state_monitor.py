#!/usr/bin/env python3
"""
Live Agent State & Workspace Artifact Monitor (G5, R4, R8).

Provides:
1. Real-time workspace artifact inspection (`inspect_workspace_progress`) that derives
   true pipeline stage completion from disk (`requirements.csv`, `traceability_matrix.csv`,
   `workspace/Architecture/`, `workspace/Code/`, `workspace/Tests/`, `logs/pull_requests.json`).
2. Atomic state & heartbeat writer (`record_agent_state`) with PID liveness tracking.
3. CLI hook (`python3 scripts/agent_state_monitor.py --ticket <id> --agent <name> ...`)
   so subagents can report live stage transitions directly during execution.
"""

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ACTIVE_RUN_PATH = os.path.join(BASE_DIR, 'logs', 'active_run.json')
PR_MANIFEST_PATH = os.path.join(BASE_DIR, 'logs', 'pull_requests.json')

if BASE_DIR not in sys.path:
    sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

import traceability_validator as tv

PIPELINE_STAGES = [
    ("Requirement Agent", 20),
    ("Architect Agent", 40),
    ("Coding Agent", 65),
    ("Unit Test Agent", 80),
    ("SW Test Agent", 95),
    ("Orchestrator Delivery", 100),
]


def is_pid_alive(pid):
    """Returns True if a process with the given numeric PID exists."""
    if not pid or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def inspect_workspace_progress(ticket_id, base_dir=BASE_DIR):
    """
    Inspects physical workspace artifacts and CSV stores for `ticket_id` to determine
    real, disk-backed completion across all 6 subagent pipeline stages.
    """
    settings = tv.load_settings(base_dir)
    req_csv = os.path.join(base_dir, settings['paths']['requirements_csv'])
    trace_csv = os.path.join(base_dir, settings['paths']['traceability_csv'])
    pr_manifest = os.path.join(base_dir, 'logs', 'pull_requests.json')

    ticket_str = str(ticket_id).strip()
    ticket_reqs = []
    if os.path.exists(req_csv) and ticket_str.isdigit():
        try:
            with open(req_csv, 'r', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    if str(row.get('github_issue_id', '')).strip() == ticket_str:
                        req_id = (row.get('req_id') or '').strip()
                        if req_id:
                            ticket_reqs.append(row)
        except Exception:
            pass

    traces = {}
    if os.path.exists(trace_csv):
        try:
            with open(trace_csv, 'r', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    rid = (row.get('req_id') or '').strip()
                    if rid:
                        traces[rid] = row
        except Exception:
            pass

    req_ids = [r['req_id'] for r in ticket_reqs]
    total_reqs = len(req_ids)

    arch_ok = 0
    code_ok = 0
    unit_ok = 0
    e2e_ok = 0

    for rid in req_ids:
        t_row = traces.get(rid, {})
        if t_row.get('architecture_doc_ref') and tv.validate_file_exists(base_dir, t_row.get('architecture_doc_ref')):
            arch_ok += 1
        if t_row.get('source_code_files') and tv.validate_file_exists(base_dir, t_row.get('source_code_files')):
            code_ok += 1
        if t_row.get('unit_test_files') and tv.validate_file_exists(base_dir, t_row.get('unit_test_files')):
            unit_ok += 1
        if (
            t_row.get('sw_test_case_id')
            and tv.validate_file_exists(base_dir, t_row.get('sw_test_case_id'))
            and t_row.get('verification_status') == 'Pass'
        ):
            e2e_ok += 1

    pr_status = None
    pr_branch = f"factory/ticket-{ticket_str}" if ticket_str.isdigit() else "N/A"
    if os.path.exists(pr_manifest) and ticket_str.isdigit():
        try:
            with open(pr_manifest, 'r', encoding='utf-8') as f:
                prs = json.load(f)
            if isinstance(prs, list):
                for rec in reversed(prs):
                    if str(rec.get('ticket_id')) == ticket_str:
                        pr_status = rec.get('status')
                        pr_branch = rec.get('head_branch', pr_branch)
                        break
        except Exception:
            pass

    def _ratio_status(ok_count, total):
        if total == 0:
            return "pending"
        if ok_count >= total:
            return "completed"
        if ok_count > 0:
            return "running"
        return "pending"

    stages = [
        {
            "agent": "Requirement Agent",
            "status": "completed" if total_reqs > 0 else "pending",
            "detail": f"{total_reqs} requirement(s): {', '.join(req_ids)}" if total_reqs > 0 else "Awaiting requirement extraction",
            "progress_weight": 20,
        },
        {
            "agent": "Architect Agent",
            "status": _ratio_status(arch_ok, total_reqs),
            "detail": f"{arch_ok}/{total_reqs} architecture blueprint(s) verified on disk",
            "progress_weight": 40,
        },
        {
            "agent": "Coding Agent",
            "status": _ratio_status(code_ok, total_reqs),
            "detail": f"{code_ok}/{total_reqs} source code mapping(s) verified on disk",
            "progress_weight": 65,
        },
        {
            "agent": "Unit Test Agent",
            "status": _ratio_status(unit_ok, total_reqs),
            "detail": f"{unit_ok}/{total_reqs} unit test suite(s) verified on disk",
            "progress_weight": 80,
        },
        {
            "agent": "SW Test Agent",
            "status": _ratio_status(e2e_ok, total_reqs),
            "detail": f"{e2e_ok}/{total_reqs} E2E black-box test(s) passing",
            "progress_weight": 95,
        },
        {
            "agent": "Orchestrator Delivery",
            "status": (
                "completed"
                if pr_status in ("CREATED", "QUEUED_LOCAL")
                else ("failed" if pr_status == "REJECTED" else "pending")
            ),
            "detail": f"Branch {pr_branch} [{pr_status or 'Pending PR'}]",
            "progress_weight": 100,
        },
    ]

    computed_progress = 5
    for stg in stages:
        if stg["status"] == "completed":
            computed_progress = max(computed_progress, stg["progress_weight"])

    return {
        "ticket_id": ticket_str,
        "req_ids": req_ids,
        "computed_progress": computed_progress,
        "stages": stages,
    }


def record_agent_state(
    agent_name,
    progress,
    message,
    ticket_id,
    mode="manual",
    ticket_title=None,
    branch=None,
    prioritization_queue=None,
    stage_status="running",
    status="running",
    active_run_path=ACTIVE_RUN_PATH,
    base_dir=BASE_DIR,
):
    """
    Atomically writes the live agent state, PID heartbeat, and disk-verified 6-stage
    pipeline progress into `logs/active_run.json`.
    """
    os.makedirs(os.path.dirname(active_run_path), exist_ok=True)
    existing = {}
    if os.path.exists(active_run_path):
        try:
            with open(active_run_path, 'r', encoding='utf-8') as f:
                existing = json.load(f)
        except Exception:
            existing = {}

    wp = inspect_workspace_progress(ticket_id, base_dir=base_dir)
    stages = wp["stages"]

    # Overlay active stage status from the caller
    matched_active = False
    for stg in stages:
        if stg["agent"].lower() in agent_name.lower() or agent_name.lower() in stg["agent"].lower():
            stg["status"] = stage_status
            if message:
                stg["detail"] = message
            matched_active = True
        elif not matched_active and stage_status == "running" and stg["status"] == "pending":
            # Earlier stages before the active agent are marked completed
            stg["status"] = "completed"

    effective_progress = max(int(progress or 0), wp["computed_progress"] if status == "idle" else int(progress or 0))
    now_ts = time.time()

    payload = {
        "status": status,
        "pid": os.getpid(),
        "heartbeat_ts": now_ts,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode or existing.get("mode", "manual"),
        "ticket": str(ticket_id),
        "ticket_title": ticket_title if ticket_title is not None else existing.get("ticket_title"),
        "branch": branch or existing.get("branch") or (f"factory/ticket-{ticket_id}" if str(ticket_id).isdigit() else None),
        "current_agent": agent_name,
        "progress": effective_progress,
        "message": message,
        "stages": stages,
        "prioritization_queue": (
            prioritization_queue
            if prioritization_queue is not None
            else existing.get("prioritization_queue", [])
        ),
    }

    tmp_path = f"{active_run_path}.tmp"
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp_path, active_run_path)
    return payload


def check_and_heal_stale_run(active_run_path=ACTIVE_RUN_PATH, grace_seconds=10.0):
    """
    Inspects `logs/active_run.json`. If `status == 'running'`, verifies that the recorded
    PID is still alive (after a short grace window for process boot). If the process has
    terminated unexpectedly, heals the state to `idle` so the UI does not spin forever.
    """
    if not os.path.exists(active_run_path):
        return {}
    try:
        with open(active_run_path, 'r', encoding='utf-8') as f:
            state = json.load(f)
    except Exception:
        return {}

    if state.get("status") != "running":
        return state

    pid = state.get("pid")
    hb = state.get("heartbeat_ts", 0)
    age = time.time() - float(hb) if hb else 0

    if pid and age > grace_seconds and not is_pid_alive(int(pid)):
        healed = {
            **state,
            "status": "idle",
            "last_mode": state.get("mode", "manual"),
            "last_ticket": str(state.get("ticket", "")),
            "last_ticket_title": state.get("ticket_title"),
            "last_branch": state.get("branch"),
            "last_result": "FAILED (Process Terminated)",
        }
        try:
            tmp_path = f"{active_run_path}.tmp"
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(healed, f, indent=2)
            os.replace(tmp_path, active_run_path)
            return healed
        except Exception:
            return state

    return state


def main():
    parser = argparse.ArgumentParser(description="Live Subagent State & Workspace Progress Monitor")
    parser.add_argument("--ticket", type=str, required=True, help="Ticket / Issue ID")
    parser.add_argument("--agent", type=str, default="Orchestrator", help="Active subagent name")
    parser.add_argument("--stage-status", type=str, default="running", choices=["running", "completed", "failed"])
    parser.add_argument("--progress", type=int, default=50, help="Progress percentage (0-100)")
    parser.add_argument("--message", type=str, default="", help="Status detail message")
    parser.add_argument("--inspect-only", action="store_true", help="Only inspect and print workspace progress JSON")
    args = parser.parse_args()

    if args.inspect_only:
        print(json.dumps(inspect_workspace_progress(args.ticket), indent=2))
        sys.exit(0)

    updated = record_agent_state(
        agent_name=args.agent,
        progress=args.progress,
        message=args.message or f"{args.agent} ({args.stage_status})",
        ticket_id=args.ticket,
        stage_status=args.stage_status,
    )
    print(json.dumps(updated, indent=2))


if __name__ == "__main__":
    main()
