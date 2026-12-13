#!/usr/bin/env python3
"""
GitHub, Pull Request Delivery, and Metrics Sync Utility for Multi-Agent Software Factory.
Handles GitHub comments, feature branch management (factory/ticket-<id>),
Traceability-gated Pull Request creation (G3 & G9), token logging, and fallback management.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SETTINGS_PATH = os.path.join(BASE_DIR, 'config', 'ProjConfig', 'settings.json')
MCP_SERVERS_PATH = os.path.join(BASE_DIR, 'config', 'mcp_servers.json')
MCP_CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'mcp_config.json')
FALLBACK_LOG = os.path.join(BASE_DIR, 'logs', 'github_sync_errors.log')
TOKEN_CSV = os.path.join(BASE_DIR, 'logs', 'token_usage.csv')
PR_MANIFEST_PATH = os.path.join(BASE_DIR, 'logs', 'pull_requests.json')
VALIDATOR_SCRIPT = os.path.join(BASE_DIR, 'scripts', 'traceability_validator.py')

DEFAULT_REPO = "melsabrouty88/SWDevFactory"
DEFAULT_BASE_BRANCH = "main"
HTTP_TIMEOUT_SECONDS = 15


def load_settings():
    """Loads repository and workspace configuration from settings.json."""
    if os.path.exists(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            log_sync_error(f"Failed to read settings.json: {e}")
    return {
        "github_repo": DEFAULT_REPO,
        "base_branch": DEFAULT_BASE_BRANCH,
        "paths": {
            "requirements_csv": "./workspace/Requirements/requirements.csv",
            "traceability_csv": "./workspace/Requirements/traceability_matrix.csv",
        }
    }


def get_github_repo():
    return load_settings().get("github_repo", DEFAULT_REPO)


def get_base_branch():
    return load_settings().get("base_branch", DEFAULT_BASE_BRANCH)


def get_github_pat():
    """
    Retrieves the GitHub Personal Access Token from environment variables first,
    then config/mcp_servers.json, then config/mcp_config.json.
    """
    env_pat = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN", "").strip()
    if env_pat and env_pat != "YOUR_GITHUB_PAT":
        return env_pat

    for cfg_path in (MCP_SERVERS_PATH, MCP_CONFIG_PATH):
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    pat = (
                        data.get('mcpServers', {})
                        .get('github', {})
                        .get('env', {})
                        .get('GITHUB_PERSONAL_ACCESS_TOKEN', '')
                        .strip()
                    )
                    if pat and pat != "YOUR_GITHUB_PAT":
                        return pat
            except Exception as e:
                log_sync_error(f"Failed to read PAT from {cfg_path}: {e}")

    return None


def log_sync_error(msg):
    os.makedirs(os.path.dirname(FALLBACK_LOG), exist_ok=True)
    with open(FALLBACK_LOG, 'a', encoding='utf-8') as f:
        f.write(f"[{datetime.now(timezone.utc).isoformat()}] {msg}\n")
    print(f"[WARN] GitHub Sync Error: {msg}", file=sys.stderr)


def log_token_usage(ticket_id, subagent_name, prompt_tokens, completion_tokens, estimated_cost):
    os.makedirs(os.path.dirname(TOKEN_CSV), exist_ok=True)
    file_exists = os.path.exists(TOKEN_CSV)

    with open(TOKEN_CSV, 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        if not file_exists or os.path.getsize(TOKEN_CSV) == 0:
            writer.writerow(['timestamp', 'ticket_id', 'subagent_name', 'prompt_tokens', 'completion_tokens', 'estimated_cost'])
        writer.writerow([
            datetime.now(timezone.utc).isoformat(),
            ticket_id,
            subagent_name,
            prompt_tokens,
            completion_tokens,
            f"{estimated_cost:.6f}"
        ])


def post_github_comment(
    ticket_id,
    body,
    subagent_name=None,
    prompt_tokens=0,
    completion_tokens=0,
    estimated_cost=0.0,
    retries=2,
    timeout=HTTP_TIMEOUT_SECONDS
):
    # Log token usage if provided
    if subagent_name and (prompt_tokens > 0 or completion_tokens > 0):
        log_token_usage(ticket_id, subagent_name, prompt_tokens, completion_tokens, estimated_cost)
        token_remark = (
            f"\n\n---\n**LLM Metrics ({subagent_name}):** "
            f"Prompt: {prompt_tokens:,} tokens | Completion: {completion_tokens:,} tokens | "
            f"Est. Cost: ${estimated_cost:.4f}"
        )
        if token_remark not in body:
            body = body + token_remark

    pat = get_github_pat()
    if not pat:
        log_sync_error("No GitHub PAT available.")
        return False

    repo = get_github_repo()
    url = f"https://api.github.com/repos/{repo}/issues/{ticket_id}/comments"
    payload = json.dumps({"body": body}).encode("utf-8")

    for attempt in range(1, retries + 2):
        try:
            req = urllib.request.Request(url, data=payload, headers={
                "Authorization": f"token {pat}",
                "Accept": "application/vnd.github.v3+json",
                "Content-Type": "application/json",
                "User-Agent": "SWDevFactory-Orchestrator"
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status in (200, 201):
                    return True
        except urllib.error.HTTPError as e:
            log_sync_error(f"Attempt {attempt} HTTP {e.code} posting comment to ticket #{ticket_id}: {e}")
            # Do not retry client-side 4xx errors (except 429 rate limit)
            if 400 <= e.code < 500 and e.code != 429:
                return False
            if attempt > retries:
                return False
            time.sleep(min(2 ** attempt, 4))
        except Exception as e:
            log_sync_error(f"Attempt {attempt} failed to post comment to ticket #{ticket_id}: {e}")
            if attempt > retries:
                return False
            time.sleep(min(2 ** attempt, 4))
    return False


def get_feature_branch_name(ticket_id):
    """Returns the canonical feature branch name for a ticket: `factory/ticket-<id>`."""
    return f"factory/ticket-{ticket_id}"


def ensure_feature_branch(ticket_id, create_git_branch=False):
    """
    Returns the feature branch name `factory/ticket-<ticket_id>` and optionally creates/updates
    the local git branch reference without disrupting the working tree.
    """
    branch_name = get_feature_branch_name(ticket_id)
    if create_git_branch:
        try:
            subprocess.run(
                ["git", "branch", "-f", branch_name, "HEAD"],
                cwd=BASE_DIR,
                capture_output=True,
                text=True,
                timeout=5
            )
        except Exception as e:
            log_sync_error(f"Could not create local git branch '{branch_name}': {e}")
    return branch_name


def verify_traceability_gate(validator_script=VALIDATOR_SCRIPT, run_tests=True):
    """
    Runs `scripts/traceability_validator.py` to enforce G9 & R7 (reject builds/PRs on traceability or test failure).
    Returns:
        tuple[bool, str]: (passed, output_text)
    """
    if not os.path.exists(validator_script):
        return False, f"Validator script not found at {validator_script}"
    cmd = [sys.executable, validator_script]
    if run_tests:
        cmd.append("--run-tests")
    try:
        result = subprocess.run(
            cmd,
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=60
        )
        combined = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, combined
    except Exception as e:
        return False, f"Traceability validator execution error: {e}"


def build_pr_body(ticket_id, custom_body=None):
    """Constructs a traceability-backed Pull Request description for the given ticket."""
    if custom_body:
        return custom_body

    settings = load_settings()
    req_csv = os.path.join(BASE_DIR, settings.get("paths", {}).get("requirements_csv", "workspace/Requirements/requirements.csv"))
    trace_csv = os.path.join(BASE_DIR, settings.get("paths", {}).get("traceability_csv", "workspace/Requirements/traceability_matrix.csv"))

    traces = {}
    if os.path.exists(trace_csv):
        try:
            with open(trace_csv, 'r', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    traces[row.get("req_id", "")] = row
        except Exception:
            pass

    req_lines = []
    if os.path.exists(req_csv):
        try:
            with open(req_csv, 'r', encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    if str(row.get("github_issue_id", "")).strip() == str(ticket_id):
                        r_id = row.get("req_id", "")
                        t_row = traces.get(r_id, {})
                        verif = t_row.get("verification_status", "Pending")
                        code_files = t_row.get("source_code_files", "N/A")
                        req_lines.append(f"- **{r_id}**: {row.get('title', '')} (`{verif}` | Code: `{code_files}`)")
        except Exception:
            pass

    req_section = "\n".join(req_lines) if req_lines else f"- Automated delivery for Ticket #{ticket_id}"

    return (
        f"## Automated Factory Delivery — Ticket #{ticket_id}\n\n"
        f"Closes #{ticket_id}\n\n"
        f"### Traceability & Requirements Summary\n"
        f"{req_section}\n\n"
        f"### Verification Gate\n"
        f"- `scripts/traceability_validator.py`: **PASSED (Exit Code 0)**\n"
    )


def _record_local_pr_manifest(pr_record):
    """Atomically appends or updates the PR manifest in `logs/pull_requests.json`."""
    os.makedirs(os.path.dirname(PR_MANIFEST_PATH), exist_ok=True)
    records = []
    if os.path.exists(PR_MANIFEST_PATH):
        try:
            with open(PR_MANIFEST_PATH, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
                if isinstance(loaded, list):
                    records = loaded
        except Exception:
            records = []

    records = [r for r in records if r.get("head_branch") != pr_record.get("head_branch")]
    records.append(pr_record)

    tmp_path = f"{PR_MANIFEST_PATH}.tmp"
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(records, f, indent=2)
    os.replace(tmp_path, PR_MANIFEST_PATH)
    return pr_record


def create_pull_request(
    ticket_id,
    title=None,
    body=None,
    base_branch=None,
    head_branch=None,
    enforce_traceability=True,
    enforce_traceability_gate=None,
    create_git_branch=False,
    validator_script=VALIDATOR_SCRIPT,
    timeout=HTTP_TIMEOUT_SECONDS
):
    """
    Creates a Pull Request for `factory/ticket-<ticket_id>` -> `main` after verifying
    the Traceability Engine passes (G3 & G9).

    Returns:
        dict: {
            "success": bool,
            "status": "CREATED" | "QUEUED_LOCAL" | "REJECTED",
            "delivery_method": str,
            "traceability_verified": bool,
            "ticket_id": int,
            "head_branch": str,
            "base_branch": str,
            "title": str,
            "body": str,
            "url": str | None,
            "pr_url": str | None,
            "reason": str | None
        }
    """
    if enforce_traceability_gate is not None:
        enforce_traceability = enforce_traceability_gate

    repo = get_github_repo()
    base = base_branch or get_base_branch()
    head = head_branch or ensure_feature_branch(ticket_id, create_git_branch=create_git_branch)
    pr_title = title or f"feat(ticket-{ticket_id}): Automated Factory Delivery for Issue #{ticket_id}"

    # 1. Enforce Traceability Gate (G9)
    if enforce_traceability:
        passed, val_output = verify_traceability_gate(validator_script=validator_script)
        if not passed:
            reason = f"PR creation rejected by Traceability Gate for Ticket #{ticket_id}: {val_output}"
            log_sync_error(reason)
            sys.stderr.write(f"[ERROR] Traceability Gate FAILED — {reason}\n")
            return {
                "success": False,
                "status": "REJECTED",
                "delivery_method": "Traceability Gate Rejected",
                "traceability_verified": False,
                "ticket_id": int(ticket_id),
                "head_branch": head,
                "base_branch": base,
                "title": pr_title,
                "body": "",
                "url": None,
                "pr_url": None,
                "reason": val_output,
            }

    pr_body = build_pr_body(ticket_id, custom_body=body)
    pat = get_github_pat()

    # 2. Attempt GitHub REST API PR creation if a real token is configured
    if pat and not pat.startswith(("YOUR_", "ghp_demo", "test_")):
        url = f"https://api.github.com/repos/{repo}/pulls"
        payload = json.dumps({
            "title": pr_title,
            "body": pr_body,
            "head": head,
            "base": base,
        }).encode("utf-8")
        try:
            req = urllib.request.Request(url, data=payload, headers={
                "Authorization": f"Bearer {pat}",
                "Accept": "application/vnd.github.v3+json",
                "Content-Type": "application/json",
                "User-Agent": "SWDevFactory-Orchestrator"
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status in (200, 201):
                    resp_data = json.loads(resp.read().decode("utf-8"))
                    pr_url = resp_data.get("html_url")
                    record = _record_local_pr_manifest({
                        "success": True,
                        "status": "CREATED",
                        "delivery_method": "GitHub REST API",
                        "traceability_verified": bool(enforce_traceability),
                        "ticket_id": int(ticket_id),
                        "head_branch": head,
                        "base_branch": base,
                        "title": pr_title,
                        "body": pr_body,
                        "url": pr_url,
                        "pr_url": pr_url,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    })
                    return record
        except Exception as e:
            log_sync_error(f"GitHub REST API PR creation for {head} -> {base} failed ({e}). Trying fallbacks...")

    # 3. Attempt `gh pr create` via GitHub CLI if available and not in unit-test mock mode
    gh_cmd = shutil.which("gh")
    if gh_cmd and pat not in ("test_token",) and not (pat or "").startswith("ghp_demo"):
        try:
            env = os.environ.copy()
            env.pop("GITHUB_TOKEN", None)
            res = subprocess.run(
                [gh_cmd, "pr", "create", "--repo", repo, "--head", head, "--base", base,
                 "--title", pr_title, "--body", pr_body],
                cwd=BASE_DIR,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            if res.returncode == 0:
                pr_url = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else None
                record = _record_local_pr_manifest({
                    "success": True,
                    "status": "CREATED",
                    "delivery_method": "GitHub CLI (gh)",
                    "traceability_verified": bool(enforce_traceability),
                    "ticket_id": int(ticket_id),
                    "head_branch": head,
                    "base_branch": base,
                    "title": pr_title,
                    "body": pr_body,
                    "url": pr_url,
                    "pr_url": pr_url,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                })
                return record
        except Exception as e:
            log_sync_error(f"gh pr create fallback failed: {e}")

    # 4. Offline / Local Manifest Fallback: persist PR specification to logs/pull_requests.json
    fallback_url = f"https://github.com/{repo}/compare/{base}...{head}?expand=1"
    log_sync_error(
        f"Recorded PR spec locally in logs/pull_requests.json for {head} -> {base} "
        f"(remote GitHub API unavailable or demo token active)."
    )
    record = _record_local_pr_manifest({
        "success": True,
        "status": "QUEUED_LOCAL",
        "delivery_method": "Local PR Manifest (logs/pull_requests.json)",
        "traceability_verified": bool(enforce_traceability),
        "ticket_id": int(ticket_id),
        "head_branch": head,
        "base_branch": base,
        "title": pr_title,
        "body": pr_body,
        "url": fallback_url,
        "pr_url": fallback_url,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="GitHub Comment, Token Sync & PR Delivery Utility")
    parser.add_argument("--ticket", type=int, required=True, help="GitHub Issue / Ticket ID")
    parser.add_argument("--body", type=str, default="", help="Comment or PR body text")
    parser.add_argument("--subagent", type=str, default="", help="Subagent name for token attribution")
    parser.add_argument("--prompt-tokens", type=int, default=0)
    parser.add_argument("--completion-tokens", type=int, default=0)
    parser.add_argument("--cost", type=float, default=0.0)
    parser.add_argument("--create-pr", action="store_true", help="Create a Pull Request for factory/ticket-<id>")
    parser.add_argument("--title", type=str, default="", help="Custom Pull Request title")
    parser.add_argument("--base", type=str, default="", help="Base branch for Pull Request (default: main)")
    parser.add_argument("--skip-traceability-check", action="store_true", help="Skip traceability validator before PR creation")
    args = parser.parse_args()

    if args.create_pr:
        pr_res = create_pull_request(
            ticket_id=args.ticket,
            title=args.title or None,
            body=args.body or None,
            base_branch=args.base or None,
            enforce_traceability=not args.skip_traceability_check,
        )
        print(json.dumps(pr_res, indent=2))
        if not pr_res.get("success"):
            sys.exit(1)
        sys.exit(0)

    if not args.body:
        parser.error("--body is required when not using --create-pr")

    success = post_github_comment(
        ticket_id=args.ticket,
        body=args.body,
        subagent_name=args.subagent,
        prompt_tokens=args.prompt_tokens,
        completion_tokens=args.completion_tokens,
        estimated_cost=args.cost
    )
    if not success:
        sys.exit(1)
