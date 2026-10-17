# SWDevFactory — Implementation Review

**Scope:** [README.md](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/README.md) and [ROADMAP.md](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/ROADMAP.md), compared against `triggers/`, `dashboard/`, `scripts/`, `config/`, `.agents/`, `agents/`, `workspace/` and `tests/`.

**What I ran:**
- **Framework tests** (`python -m unittest discover -s tests`): 22 tests, **4 failures**.
- **Generated unit tests** (`node workspace/Tests/Unit/*.test.js`): all pass.
- **Cypress E2E tests:** not runnable. Cypress isn't installed, and the `test` script in `workspace/package.json` is still the npm placeholder.

> [!CAUTION]
> **Most urgent finding:** a real GitHub personal access token (`ghp_vyOk…`) is in the git history, and that history is **pushed to `origin/main`**. Commit `e410b98` replaced it in the current files but did not remove it from earlier commits. Revoke the token on GitHub now. Cleaning the history (e.g. `git filter-repo`) is secondary to revoking it.

---

## 1. Missing Requirements / Gaps

| # | Requirement (source) | Current state | Gap |
|---|---|---|---|
| G1 | **Auto mode / ticket prioritization**: README Workflow §1, ROADMAP P1 | `--auto` sends the prompt *"process ticket #101"*. The `user_instruction` that asks the agent to prioritize is built but never used ([run_orchestrator.py#L88-L148](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py#L88-L148)). | Not implemented |
| G2 | **Job Scheduler**: README Core Features, ROADMAP P5 | "Save Schedule" only shows a success message labelled *"(Mocked)"*. Nothing is saved and nothing runs on a schedule ([app.py#L131-L136](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py#L131-L136)). | Not implemented |
| G3 | **Delivery: open a PR via GitHub MCP**: README Workflow §6 | Agents commit straight to `main`. No pull request is ever created. | Not implemented |
| G4 | **System Logs / execution-log view with error and warning summaries**: README "Inside the Dashboard", ROADMAP P5 | The tab is commented out. `logs/last_run.log` is written but never shown in the UI. | Removed |
| G5 | **Live agent state monitor**: ROADMAP P5 | Progress after a CLI handoff is a **hard-coded timer** (2 s per stage) that doesn't reflect any real agent activity ([run_orchestrator.py#L194-L211](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py#L194-L211)). | Fake |
| G6 | **Home page metrics** | "Pending Tickets" and "Traceability Health" always show `--`. "Configured Subagents" is hard-coded to `5`. | Placeholder |
| G7 | **Traceability visualization (Sankey or interactive table)**: ROADMAP P5 | A plain table. The `unit_test_files` and `sw_test_case_id` columns are hidden, so the view stops at the code. | Partial |
| G8 | **Bidirectional traceability**: README Core Features | The validator only checks requirement → artifact. It never finds orphaned matrix rows or code/test files that no requirement points to, and it never checks the `@req_id` tags inside source files. | Partial |
| G9 | **Orchestrator rejects builds or PRs when traceability fails**: ROADMAP P4 | Only written into the agent's prompt. No code enforces it, and `verification_status` is **written by the agents themselves**; the validator never runs a test. | Not enforced |
| G10 | **Code execution / linter tools for the Coding Agent**: ROADMAP P3 | No linter config, no test runner, and `workspace/package.json` has `"test": "echo Error…"`. | Missing |
| G11 | **CSV MCP (`@ishayoyo/excel-mcp`)**: ROADMAP P1 | Configured only in `config/mcp_config.json`. The trigger reads `config/mcp_servers.json`, which has no `csv` entry (this is one of the failing tests). `.agents/mcp_config.json` no longer exists. Agents write the CSVs directly. | Config drift |
| G12 | **CSV schemas enforced**: ROADMAP P1 | `config/ProjConfig/schemas/*.json` exist, but no code reads them. | Unused |
| G13 | **Token and cost analytics**: README | The numbers in `token_usage.csv` are **estimates the agents wrote themselves**, not metered usage. The bar chart is disabled. | Unreliable |
| G14 | **`config/.env.example` and PAT documentation**: ROADMAP P1 | Missing. | Missing |
| G15 | **Configurable workspace**: README | `settings.json` sets `test_dir` to `workspace/Test`, but the tests live in `workspace/Tests`. Both folders exist. | Drift |
| G16 | **Requirement status lifecycle** | `REQ-1-01` and `REQ-1-02` still say `Pending` in `requirements.csv` but `Pass` in the matrix. Nothing keeps the two in sync. | Inconsistent |
| G17 | **One source of truth for agent definitions**: README | There are two copies: `agents/*.md` and `.agents/skills/*/SKILL.md`. The trigger loads `agents/orchestrator_agent.md` and then never uses it. | Drift |

---

## 2. Reliability Risks & Vulnerabilities

### Critical
| ID | Finding | Location |
|---|---|---|
| R1 | **Leaked GitHub token**, pushed to the remote (see the caution box above). | git history, `config/mcp_config.json` |
| R2 | **Agents run with every permission and no human in the loop.** `--dangerously-skip-permissions` plus `shell=True`, triggered from a dashboard with no login. Streamlit listens on all network interfaces by default, so anyone on your network could start an agent that runs arbitrary commands on your Mac. | [run_orchestrator.py#L177-L178](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py#L177-L178), [app.py#L98-L124](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py#L98-L124) |

### High
| ID | Finding | Location |
|---|---|---|
| R3 | **Silent false success**, which breaks the README's own rule against silent failures. (a) When `agy` is missing, simulated mode reports `Status: SUCCESS`. (b) When the CLI exits 0, the run is reported as successful even if no work was produced. | [run_orchestrator.py#L194-L224](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py#L194-L224) |
| R4 | **Dashboard stuck on "running" forever.** The dashboard writes `running` *before* it starts the trigger. If the trigger stops early (non-numeric ticket ID rejected by argparse, missing PAT, missing `npx`, crash, killed process), nothing ever resets the status. The dashboard then reruns every 2 s indefinitely. | [app.py#L102-L112](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py#L102-L112), [run_orchestrator.py#L47,L53,L109](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py#L47-L109) |
| R5 | **No guard against concurrent runs.** Clicking twice, or one manual run plus a scheduled one, starts two pipelines. Both write the same CSVs and `active_run.json` and commit to the same branch. | `app.py`, `run_orchestrator.py` |
| R6 | **No timeouts.** `subprocess.run(agy …)` and `urlopen` can hang forever, and with R4 the UI never recovers. | [run_orchestrator.py#L178](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py#L178), [github_sync.py#L75](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py#L75) |
| R7 | **"Pass" is a claim, not a check.** The validator trusts the `verification_status` text, which an agent (or `sed`) can set without running any test. The E2E suites have never been run. | [traceability_validator.py#L79-L81](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/traceability_validator.py#L79-L81) |

### Medium
| ID | Finding | Location |
|---|---|---|
| R8 | **Non-atomic status writes and swallowed errors.** The dashboard can read a half-written `active_run.json`, and `except Exception: pass` hides it (the panel just goes blank). | [app.py#L69-L70](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py#L69-L70) |
| R9 | **Two config files for the token.** The trigger reads `mcp_servers.json`, while `github_sync.py` reads `mcp_config.json`. Both currently hold the dummy token, yet the trigger's check (`!= "YOUR_GITHUB_PAT"`) treats it as valid. | `run_orchestrator.py#L30-L37`, `github_sync.py#L15` |
| R10 | **Retries not tuned.** `github_sync.py` retries 4xx errors such as 401/404 (pointless), uses no backoff, and has the repository owner/name hard-coded. | [github_sync.py#L64-L82](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py#L64-L82) |
| R11 | **Validator robustness.** Duplicate `req_id` rows silently overwrite each other. A missing column raises `KeyError`. No encoding is specified. Absolute paths and `../` paths are accepted, so a reference can point outside the workspace. | `traceability_validator.py` |
| R12 | **Dashboard starts the trigger with the wrong Python.** It runs `python3` from `PATH` instead of `sys.executable`, so the trigger may run outside the venv. The ticket ID isn't checked to be numeric before launch, which leads straight to R4. | [app.py#L117-L120](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py#L117-L120) |
| R13 | **Unpinned dependencies** (`streamlit>=1.65`) are what broke Altair. `pandas` is listed twice. | `requirements.txt` |
| R14 | **Framework tests out of sync with the code:** 4 of 22 fail (MCP `csv` key, Popen vs run, and two trigger tests that would launch the real `agy`). | `tests/test_phase1.py`, `test_phase5.py` |

### Low
| ID | Finding | Location |
|---|---|---|
| R15 | **Validation and parsing disagree.** `validateInterval` uses `Number()` while the code then uses `parseFloat()`. For `"0x10"`, validation passes (16) but the parsed value is 0, so `start(0)` fails without any message. Tiny values like `1e-9` are accepted and produce a busy-loop timer. | [app.js#L305-L360](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/workspace/Code/app.js#L305-L360) |
| R16 | **Fragile prompt quoting.** The `echo "…" \| agy` shell pipe only escapes `"`. It's safe today because the ticket ID is an int, but it breaks as soon as free text goes into the prompt. | `run_orchestrator.py#L176-L177` |
| R17 | **Stray files committed:** `__pycache__` in `workspace/Code`, `test_st.py` and `.DS_Store`. `.gitignore` covers only one file. | repo root |
| R18 | **Deprecated calls:** `datetime.utcnow()` and `use_container_width`. | `report_generator.py`, `app.py` |

---

## 3. Actionable Fixes

### F1: Secrets (R1, R9, G14)
1. Revoke `ghp_vyOk…` on GitHub, then clean the history with `git filter-repo --replace-text`.
2. Keep exactly **one** config file. Read the token from the environment (`.env`, which stays untracked), never from JSON:
```python
# config loader (shared)
pat = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN", "")
if not pat or pat.startswith(("YOUR_", "ghp_demo")):
    fail("GITHUB_PERSONAL_ACCESS_TOKEN not set (see config/.env.example)")
```
3. Add the following to `.gitignore`: `.env`, `config/mcp_*.json`, `__pycache__/`, `.DS_Store`, `logs/*.log`, `logs/active_run.json`.

### F2: Lock down execution (R2, R16)
- Bind Streamlit to localhost only: `streamlit run dashboard/app.py --server.address 127.0.0.1`.
- Drop `--dangerously-skip-permissions`. Use the CLI's allow-list instead, or run the agent in a container or sandbox.
- Call `agy` without a shell:
```python
proc = subprocess.run([agy_cmd, "-p", prompt], capture_output=True, text=True, timeout=3600)
```

### F3: Honest status reporting (R3, R4, R6, R8, G5)
Wrap the whole trigger so the status file is **always** finalized, written atomically, and includes the process ID (PID) so the dashboard can spot dead runs:
```python
def write_status(**state):
    tmp = status_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({**state, "pid": os.getpid(), "ts": time.time()}, f)
    os.replace(tmp, status_path)          # atomic

def main():
    try:
        ...
    except subprocess.TimeoutExpired:
        write_status(status="failed", error="agy timed out")
        sys.exit(1)
    except BaseException as e:            # includes SystemExit
        write_status(status="failed", error=str(e))
        raise
    else:
        write_status(status="idle", last_result="success")
```
- **Delete** the simulated-success branch and the timed fake progress. A missing `agy` should end in `FAILED`.
- Treat a run as successful only if expected artifacts changed. For example, compare the modification time and row count of `requirements.csv` for this ticket before and after the run, and fail if nothing new appeared.
- In the dashboard, treat `running` as stale when the PID is no longer alive or the heartbeat is older than N minutes:
```python
def pid_alive(pid):
    try: os.kill(pid, 0); return True
    except OSError: return False
```

### F4: Concurrency lock (R5)
```python
import fcntl
lock = open(os.path.join(base, "logs", ".orchestrator.lock"), "w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    fail("Another pipeline run is already in progress")
```
(On Windows use `msvcrt.locking`, or the `filelock` package.)

### F5: Validate input in the dashboard (R12)
```python
if not ticket_id.strip().isdigit():
    st.warning("Ticket ID must be a positive integer."); st.stop()
subprocess.Popen([sys.executable, trigger_script, "--ticket", ticket_id.strip()],
                 stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
```

### F6: Make the traceability engine prove things (R7, R11, G8, G9, G12, G16)
- **Validate first:** check columns against the JSON schemas, reject duplicate `req_id`s, and confine paths to the workspace:
```python
full = os.path.realpath(os.path.join(base_dir, p))
if not full.startswith(os.path.realpath(workspace_root) + os.sep): return False
```
- **Reverse direction:** flag matrix rows whose `req_id` isn't in `requirements.csv`, and flag code or test files no requirement references. Optionally `grep` for the `@req_id` tags.
- **Run the tests instead of trusting the CSV:** add a `--run-tests` flag that executes each `unit_test_files` entry (`node …`) and the E2E runner, and only derives `Pass` from exit code 0.
- Have the validator, not the agent, update both `verification_status` and `requirements.csv.status`.

### F7: GitHub sync (R6, R10)
```python
with urllib.request.urlopen(req, timeout=15) as resp: ...
except urllib.error.HTTPError as e:
    if 400 <= e.code < 500 and e.code != 429: break   # don't retry auth/404
time.sleep(2 ** attempt)
```
Read the owner and repository name from `settings.json` (`"github_repo": "owner/name"`).

### F8: Housekeeping (R13–R15, R17, G15, G17)
- **Dependencies:** pin them in `requirements.txt`, e.g. `streamlit==1.x.y`, `altair==5.4.*`, `typing_extensions<4.16`. Then re-enable the bar chart.
- **Framework tests:** fix the 4 failures, and mock `agy` in the trigger tests so they never start a real agent.
- **Workspace folders:** merge `workspace/Test` into `workspace/Tests` and update `settings.json`.
- **Agent definitions:** keep `.agents/skills/*/SKILL.md` as the single source and delete `agents/*.md`, or generate one copy from the other.
- **Interval input (`app.js`):** use the same parser for validation and use, and set a minimum interval:
```js
const num = Number(value);
return Number.isFinite(num) && num >= 0.5 && num <= 3600;
```
- **E2E tests:** add `cypress` to `workspace/package.json` and set `"test": "node Tests/Unit/app.test.js && node Tests/Unit/timer.test.js"`.

### F9: Close the spec gaps (G1–G4, G6, G7, G13)
| Gap | Minimal implementation |
|---|---|
| Auto mode (G1) | Send `user_instruction` (with no ticket number) to `agy` in `--auto` mode. Optionally pre-rank tickets in Python via `gh issue list --json number,labels,createdAt`. |
| Scheduler (G2) | Save the schedule to `config/schedule.json`. Have a small `scripts/scheduler.py` daemon (APScheduler), or a cron/launchd entry, run `run_orchestrator.py --auto`. |
| PR delivery (G3) | Have the orchestrator create a `factory/ticket-<id>` branch and open the PR with `gh pr create`, but only after the validator returns exit 0. |
| Logs tab (G4) | Restore the tab. Show `last_run.log`, highlight lines containing `[ERROR]` or `[WARN]`, and parse the `Execution Summary` block into metric cards. |
| Home metrics (G6) | Pending tickets: count requirement rows not yet `Pass`. Traceability health: the validator's pass ratio. Subagents: count `.agents/skills/*`. |
| Traceability view (G7) | Show all columns, plus a Sankey chart (`plotly`) for Requirement → Architecture → Code → Unit → E2E. |
| Token metering (G13) | Record real usage from the CLI or API response (if `agy` provides it) rather than agent estimates. Otherwise label the numbers as estimates in the UI. |

---

## 4. Proposed Functional Enhancements (after the fixes)
1. **Human approval gate:** pause before PR creation, with an Approve/Reject button in the dashboard. Combine with the defect loop so a rejection re-runs the Coding Agent with the reviewer's notes.
2. **Run history:** a `logs/runs/<run_id>/` folder per run (status, log, artifact diff, tokens), browsable and comparable in the dashboard.
3. **CI mirror:** a GitHub Actions workflow that runs the traceability validator with tests on every factory PR, so the gate doesn't depend on your local machine.
4. **Per-ticket budget:** stop a run when estimated cost or time exceeds a configurable limit set in `settings.json`.
5. **Requirement change impact:** when a requirement row changes, use the matrix to mark its downstream architecture, code and tests as `Stale` and re-run only the affected agents.
6. **Notifications:** Slack, email or a GitHub mention on `FAILED` runs or when clarification is needed.
7. **Multi-repo support:** move `github_repo` and workspace settings into per-project configs, selectable in the dashboard.
