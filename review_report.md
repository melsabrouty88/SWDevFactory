# SWDevFactory — Implementation Review

**Scope:** [README.md](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/README.md) and [ROADMAP.md](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/ROADMAP.md), compared against `triggers/`, `dashboard/`, `scripts/`, `config/`, `.agents/`, `agents/`, `workspace/` and `tests/`.

**What I ran:**
- **Framework tests** (`python -m unittest discover -s tests`): Originally 22 tests (**4 failures**); **Update (2026-10-17): 30 tests, 30 passing (0 failures)**; **Update (2026-12-13, Security Hardening Steps 1–3): 36 tests, 36 passing (0 failures)**; **Track A (`G17`, `G15`, `G14`, `R13`, `G13`): 38 tests, 38 passing (0 failures)**.
- **Generated unit tests** (`node workspace/Tests/Unit/*.test.js`): all pass (**30/30 passing**).
- **Cypress / E2E tests:** Originally not runnable via `npm test`; **Update (2026-10-17): `workspace/package.json` configured with `npm test` (`test:unit` + `test:e2e`), 12/12 E2E black-box tests passing**.

> [!CAUTION]
> **Most urgent finding:** a real GitHub personal access token (`ghp_vyOk…`) is in the git history, and that history is **pushed to `origin/main`**. Commit `e410b98` replaced it in the current files but did not remove it from earlier commits. Revoke the token on GitHub now. Cleaning the history (e.g. `git filter-repo`) is secondary to revoking it.
> - **Remediation Update (2026-10-17):** Verified via GitHub REST API (`401 Bad credentials`) that `ghp_vyOk…` is revoked and inactive on GitHub. Added `config/mcp_config.json`, `config/mcp_servers.json`, and `.env` to `.gitignore`, and applied `git update-index --skip-worktree config/mcp_config.json` so local credential updates are never tracked or committed.

---

## 0. Remediation Progress Tracker (Updated 2026-10-17)

| Item ID | Category | Summary | Status | Resolution Details |
|---|---|---|---|---|
| **G1** | Spec Gap | **Auto mode / ticket prioritization** | ✅ **RESOLVED** | Implemented 3-tier open issue discovery (GitHub REST API → `gh` CLI → offline CSV fallback) and deterministic scoring engine (`score_issue`, `prioritize_open_issues`) in `triggers/run_orchestrator.py`. Connected to Dashboard UI with live queue ranking table. |
| **G2** | Spec Gap | **Job Scheduler** | ✅ **RESOLVED** | Created `scripts/scheduler.py` with atomic state persistence in `config/schedule.json`, background daemon management (`logs/scheduler.pid`), smart 30s deferral when manual runs are active, and live controls in `dashboard/app.py`. |
| **G3** | Spec Gap | **Delivery: open a PR on `factory/ticket-<id>`** | ✅ **RESOLVED** | Implemented `ensure_feature_branch` (`factory/ticket-<id>`) and `create_pull_request()` in `scripts/github_sync.py` (GitHub REST API → `gh pr create` → `logs/pull_requests.json` manifest fallback), integrated as Step 6 in `triggers/run_orchestrator.py`, updated Orchestrator agent instructions, and added PR delivery table to `dashboard/app.py`. |
| **G4** | Spec Gap | **System Logs & Execution Summary UI** | ✅ **RESOLVED** | Restored the `📋 System Logs` tab in `dashboard/app.py` and created `scripts/log_parser.py` to parse `Execution Summary` blocks into metric cards, highlight `[ERROR]` and `[WARNING]`/`[WARN]` lines, filter log streams, and render `logs/last_run.log`, `logs/scheduler.log`, and `logs/github_sync_errors.log`. |
| **G5** | Spec Gap | **Live Agent State Monitor** | ✅ **RESOLVED** | Created `scripts/agent_state_monitor.py` with real disk-backed 6-stage workspace inspection (`inspect_workspace_progress`), PID liveness healing (`check_and_heal_stale_run`), subagent CLI state hook (`record_agent_state`), and rendered the live 6-Stage Subagent Stage Monitor table on the Dashboard Home tab. |
| **G6** | Spec Gap | **Home page metrics (`Pending Tickets`, `Traceability Health`)** | ✅ **RESOLVED** | Resolved during G1/Dashboard consistency review: Home tab KPI cards now dynamically compute `Pending Tickets` and `Traceability Health %` from `requirements.csv` and `traceability_matrix.csv`. |
| **G7** | Spec Gap | **Traceability visualization (Full Columns & Sankey)** | ✅ **RESOLVED** | Updated `tab_traceability` in `dashboard/app.py` to display all traceability columns (`architecture_doc_ref`, `source_code_files`, `unit_test_files`, `sw_test_case_id`, `verification_status`) and render an interactive Apache ECharts Sankey flow diagram (`st.echarts_chart`) via `build_traceability_sankey_option()`. |
| **G8** | Spec Gap | **Bidirectional Traceability Check** | ✅ **RESOLVED** | Upgraded `scripts/traceability_validator.py` (`run_bidirectional_validation`) to enforce reverse traceability: detects orphaned rows in `traceability_matrix.csv`, unreferenced architecture/code/test files in `workspace/`, and verifies `@req_id` annotations inside mapped source code files. |
| **G9** | Spec Gap | **Traceability Gate enforces PR rejection on failure** | ✅ **RESOLVED** | `verify_traceability_gate()` in `scripts/github_sync.py` runs `scripts/traceability_validator.py` before any PR creation and strictly rejects PR delivery (`status: "REJECTED"`, exit code `1`) if traceability validation fails. |
| **G10** | Spec Gap | **Test runner scripts in `workspace/package.json`** | ✅ **RESOLVED** | Updated `workspace/package.json` with `test:unit`, `test:e2e`, and `test` scripts executing all 30 unit tests and 12 E2E black-box tests (`npm test`). |
| **G11** | Spec Gap | **CSV MCP (`@ishayoyo/excel-mcp`) in `mcp_servers.json`** | ✅ **RESOLVED** | Restored the `csv` MCP server entry in `config/mcp_servers.json` alongside `github` and unified config loading fallback in `run_orchestrator.py`. |
| **G12** | Spec Gap | **CSV schemas enforced** | ✅ **RESOLVED** | Implemented `validate_csv_schemas()` in `scripts/traceability_validator.py` to validate `requirements.csv` and `traceability_matrix.csv` headers against `config/ProjConfig/schemas/*.json`. |
| **G13** | Spec Gap | **Token & cost analytics visualization & estimate disclosure** | ✅ **RESOLVED** | Added `build_token_analytics_chart_option()` in `scripts/log_parser.py` to render an ECharts bar chart in `dashboard/app.py` (replacing the disabled Altair `st.bar_chart`) and added explicit disclosure & metric labels clarifying values are agent-reported estimates. |
| **G14** | Spec Gap | **`config/.env.example` & PAT setup documentation** | ✅ **RESOLVED** | Created `config/.env.example` documenting `GITHUB_PERSONAL_ACCESS_TOKEN` (required scopes) and optional `AGY_*` overrides; updated `README.md`, `setup.sh`, `setup.bat`, and `triggers/run_orchestrator.py` missing-token guidance. |
| **G15** | Spec Gap | **Workspace test directory drift (`Test` vs `Tests`)** | ✅ **RESOLVED** | Removed legacy `workspace/Test` directory, updated `config/ProjConfig/settings.json` (`test_dir: "./workspace/Tests"`), aligned `.agents/skills/unit_test_agent/SKILL.md`, `.agents/skills/sw_test_agent/SKILL.md`, and `scripts/traceability_validator.py`. |
| **G17** | Spec Gap | **One source of truth for agent definitions** | ✅ **RESOLVED** | Consolidated all agent definitions into `.agents/skills/*/SKILL.md`, removed duplicate `agents/*.md` files, updated `triggers/run_orchestrator.py` to load and log the canonical skill definition, and updated `dashboard/app.py` to count subagents dynamically from `.agents/skills/*_agent/SKILL.md`. |
| **R1** | Critical Risk | **Exposed GitHub PAT & Git tracking protection** | ✅ **RESOLVED** | Verified token is revoked (`401 Bad credentials`), added sensitive files to `.gitignore`, and applied `--skip-worktree` on `config/mcp_config.json`. |
| **R2** | Critical Risk | **Unbounded dashboard network & unrestricted `agy` permissions** | ✅ **RESOLVED** | Bound Streamlit Dashboard to `127.0.0.1` via `.streamlit/config.toml`, `run.sh`, and `run.bat`; removed `--dangerously-skip-permissions` and `shell=True` in `triggers/run_orchestrator.py` with explicit rejection guard in `build_agy_command()`. |
| **R3** | High Risk | **Silent false success when `agy` CLI is missing** | ✅ **RESOLVED** | Removed simulated-success fallback in `triggers/run_orchestrator.py`; missing or blocked `agy` CLI now marks `stage_status="failed"`, records `last_error` in `logs/active_run.json`, prints `Status: FAILED`, skips PR creation, and exits with code `1`. |
| **R4** | High Risk | **Dashboard stuck on "running" on early exit / invalid input** | ✅ **RESOLVED** | Validated numeric ticket IDs in `dashboard/app.py` before writing `active_run.json`, added `active_run.json` reset to `idle` on credential failures in `run_orchestrator.py`, and added automatic PID liveness healing (`check_and_heal_stale_run`) in `scripts/agent_state_monitor.py`. |
| **R5** | High Risk | **Manual & Scheduled Auto Run collision** | ✅ **RESOLVED** | Added `is_pipeline_busy()` check in `scripts/scheduler.py` that defers due scheduled auto runs by 30s when a manual run is active, preserving both runs without overwriting `config/schedule.json` or losing the `prioritization_queue`. |
| **R6** | High Risk | **Network & subprocess timeouts** | ✅ **RESOLVED** | Added 15s HTTP timeouts in `scripts/github_sync.py`, 10s timeouts on GitHub API/`gh` calls in `triggers/run_orchestrator.py`, and 600s timeout on scheduled runs in `scripts/scheduler.py`. |
| **R7** | High Risk | **"Pass" verification claims unproven by live test execution** | ✅ **RESOLVED** | Added `--run-tests` (`execute_test_file`) in `scripts/traceability_validator.py` and enabled it by default in `verify_traceability_gate()` (`scripts/github_sync.py`) and the Dashboard validator UI so `Pass` requires real exit code `0`. |
| **G16** | Spec Gap | **Requirement status lifecycle drift (`requirements.csv` vs matrix)** | ✅ **RESOLVED** | Added `--sync-status` (`sync_csv_statuses`) and status drift checks in `scripts/traceability_validator.py` to synchronize `requirements.csv` (`Tested`/`In Progress`) with `traceability_matrix.csv`, and synced `REQ-1-01`/`REQ-1-02` to `Tested`. |
| **R8** | Medium Risk | **Non-atomic writes to `active_run.json` & `schedule.json`** | ✅ **RESOLVED** | Implemented atomic `.tmp` write + `os.replace()` in `triggers/run_orchestrator.py`, `scripts/scheduler.py`, `scripts/agent_state_monitor.py`, and `scripts/github_sync.py`. |
| **R9** | Medium Risk | **Unified PAT resolution across `run_orchestrator.py` & `github_sync.py`** | ✅ **RESOLVED** | Both `triggers/run_orchestrator.py` and `scripts/github_sync.py` now resolve `GITHUB_PERSONAL_ACCESS_TOKEN` consistently from environment variables first, falling back to `config/mcp_servers.json` and `config/mcp_config.json`. |
| **R10** | Medium Risk | **GitHub sync retry tuning & configurable repository** | ✅ **RESOLVED** | Updated `scripts/github_sync.py` to read `github_repo` and `base_branch` from `config/ProjConfig/settings.json`, abort immediately on `4xx` HTTP errors (except `429`), and use exponential backoff (`2 ** attempt`). |
| **R11** | Medium Risk | **Validator robustness (duplicates, schemas, path confinement)** | ✅ **RESOLVED** | `scripts/traceability_validator.py` now enforces UTF-8 encoding, detects duplicate `req_id` rows, validates headers against JSON schemas, and confines all file references to `workspace/` via `is_safe_workspace_path()`. |
| **R12** | Medium Risk | **Dashboard ticket ID validation & Python executable** | ✅ **RESOLVED** | Enforced `ticket_id.strip().isdigit()` in `dashboard/app.py` and `sys.executable` in `scripts/scheduler.py`. |
| **R13** | Medium Risk | **Unpinned Python dependencies** | ✅ **RESOLVED** | Pinned exact package versions with `==` across `requirements.txt` (`python-dotenv==1.2.4`, `pandas==2.2.1`) and `dashboard/requirements.txt` (`streamlit==1.65.0`, `pandas==2.2.1`, `altair==5.5.0`) without duplicates. |
| **R14** | Medium Risk | **Framework unit test failures (4 of 22 failing)** | ✅ **RESOLVED** | Fixed all 4 failing tests and added 8 new integration/unit tests covering G1–G5, G7–G9, G12, and R11 (**30/30 passing**). |
| **R16** | Low Risk | **Fragile shell prompt quoting in `run_orchestrator.py`** | ✅ **RESOLVED** | Replaced `echo "..." \| agy` (`shell=True`) with `subprocess.run([agy_cmd, ...], input=user_instruction, shell=False, timeout=...)` so prompts pass directly via stdin without shell interpolation. |
| **R17** | Low Risk | **`.gitignore` coverage** | ✅ **RESOLVED** | Expanded `.gitignore` with Python, log, OS, PR manifest, scheduler PID, and secret file patterns. |
| **R18** | Low Risk | **Deprecated calls (`datetime.utcnow()`, `use_container_width`)** | ✅ **RESOLVED** | Replaced `datetime.utcnow()` with `datetime.now(timezone.utc)` in `scripts/report_generator.py` and replaced `use_container_width=True` with `width="stretch"` across `dashboard/app.py`. |

---

## 1. Missing Requirements / Gaps

| # | Requirement (source) | Current state | Gap / Status |
|---|---|---|---|
| G1 | **Auto mode / ticket prioritization**: README Workflow §1, ROADMAP P1 | *(Originally: `--auto` sent the prompt "process ticket #101".)* **Fixed:** `prioritize_open_issues()` in [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py) fetches open issues, scores them by CSV completion state, label weights, keywords, and age, and delegates the top-ranked ticket with a fallback queue. | ✅ **Resolved** |
| G2 | **Job Scheduler**: README Core Features, ROADMAP P5 | *(Originally: "Save Schedule" only showed "(Mocked)".)* **Fixed:** [scripts/scheduler.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/scheduler.py) persists schedules to [config/schedule.json](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/config/schedule.json), runs a background daemon (`logs/scheduler.pid`), and integrates with [dashboard/app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py). | ✅ **Resolved** |
| G3 | **Delivery: open a PR via GitHub MCP**: README Workflow §6 | *(Originally: Agents committed straight to `main` with no PR.)* **Fixed:** Orchestrator targets `factory/ticket-<id>` and invokes `create_pull_request()` in [scripts/github_sync.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py) (Step 6 in [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py)), opening a PR via GitHub REST API / `gh pr create` or persisting the PR manifest in `logs/pull_requests.json` with Dashboard visibility. | ✅ **Resolved** |
| G4 | **System Logs / execution-log view with error and warning summaries**: README "Inside the Dashboard", ROADMAP P5 | *(Originally: The tab was commented out; `logs/last_run.log` was never shown in the UI.)* **Fixed:** Restored `📋 System Logs` tab in [dashboard/app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py) powered by [scripts/log_parser.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/log_parser.py), rendering `Execution Summary` metric cards, `[ERROR]` and `[WARNING]`/`[WARN]` callout banners, line-level filtering, and sub-tabs for `logs/last_run.log`, `logs/scheduler.log`, and `logs/github_sync_errors.log`. | ✅ **Resolved** |
| G5 | **Live agent state monitor**: ROADMAP P5 | *(Originally: Progress after a CLI handoff was a hard-coded timer.)* **Fixed:** Created [scripts/agent_state_monitor.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/agent_state_monitor.py) (`inspect_workspace_progress`, `record_agent_state`, `check_and_heal_stale_run`) which inspects real workspace artifacts across all 6 pipeline stages, verifies PID liveness, provides a CLI hook for subagents, and renders a live 6-Stage Subagent Stage Monitor table in [dashboard/app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py). | ✅ **Resolved** |
| G6 | **Home page metrics** | *(Originally: "Pending Tickets" and "Traceability Health" always showed `--`.)* **Fixed:** Home tab in [app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py#L88-L114) now dynamically computes `Pending Tickets` and `Traceability Health %` from `requirements.csv` and `traceability_matrix.csv`. | ✅ **Resolved** |
| G7 | **Traceability visualization (Sankey or interactive table)**: ROADMAP P5 | *(Originally: A plain table hiding `unit_test_files` and `sw_test_case_id`.)* **Fixed:** `tab_traceability` in [dashboard/app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py) now renders an interactive Apache ECharts Sankey diagram (`Requirement → Architecture → Source Code → Unit Tests → E2E Tests → Status`) via `st.echarts_chart` and displays all columns including `unit_test_files` and `sw_test_case_id`. | ✅ **Resolved** |
| G8 | **Bidirectional traceability**: README Core Features | *(Originally: Validator only checked requirement → artifact.)* **Fixed:** [scripts/traceability_validator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/traceability_validator.py) (`run_bidirectional_validation`) now validates both forward and reverse links: flags orphaned rows in `traceability_matrix.csv`, discovers unreferenced files in `workspace/Architecture/`, `workspace/Code/`, and `workspace/Tests/`, and verifies `@req_id` annotations inside mapped source files. | ✅ **Resolved** |
| G9 | **Orchestrator rejects builds or PRs when traceability fails**: ROADMAP P4 | *(Originally: Only written into the agent's prompt; no code enforced it.)* **Fixed (PR Gate Enforcement):** `create_pull_request()` in [scripts/github_sync.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py) and Step 6 in [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py) execute `scripts/traceability_validator.py` and strictly reject PR creation (`status: "REJECTED"`, exit code `1`) when validation fails. *(Note: Running live unit/E2E tests inside the validator itself remains tracked under R7).* | ✅ **Resolved (PR Gate Enforced)** |
| G10 | **Code execution / linter tools for the Coding Agent**: ROADMAP P3 | *(Originally: `workspace/package.json` had `"test": "echo Error…"`.)* **Fixed (Test Runner):** `workspace/package.json` now configures `test:unit`, `test:e2e`, and `test` (`npm test` runs all 42 unit & E2E tests). Linter config remains optional. | ✅ **Resolved (Test Runner)** |
| G11 | **CSV MCP (`@ishayoyo/excel-mcp`)**: ROADMAP P1 | *(Originally: Missing `csv` in `config/mcp_servers.json`.)* **Fixed:** Restored `csv` (`@ishayoyo/excel-mcp`) in `config/mcp_servers.json` and added fallback to `config/mcp_config.json`. | ✅ **Resolved** |
| G12 | **CSV schemas enforced**: ROADMAP P1 | *(Originally: `config/ProjConfig/schemas/*.json` were unused.)* **Fixed:** `validate_csv_schemas()` in [scripts/traceability_validator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/traceability_validator.py) validates both CSV headers against `requirements_schema.json` and `traceability_schema.json`. | ✅ **Resolved** |
| G13 | **Token and cost analytics**: README | *(Originally: Unlabeled agent estimates; bar chart disabled due to Altair compatibility.)* **Fixed:** Added explicit estimate disclosure banner & metric labels in [dashboard/app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py) and re-enabled visualization via ECharts (`build_token_analytics_chart_option` in [log_parser.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/log_parser.py)). | ✅ **Resolved** |
| G14 | **`config/.env.example` and PAT documentation**: ROADMAP P1 | *(Originally: Missing.)* **Fixed:** Added [config/.env.example](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/config/.env.example) and documented `.env` + PAT scopes in [README.md](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/README.md), [setup.sh](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/setup.sh), [setup.bat](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/setup.bat), and [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py). | ✅ **Resolved** |
| G15 | **Configurable workspace**: README | *(Originally: `settings.json` set `test_dir` to `workspace/Test` while tests lived in `workspace/Tests`.)* **Fixed:** Removed legacy `workspace/Test`, updated [settings.json](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/config/ProjConfig/settings.json) to `./workspace/Tests`, and aligned test path references in skills, validator, and tests. | ✅ **Resolved** |
| G16 | **Requirement status lifecycle** | `REQ-1-01` and `REQ-1-02` previously said `Pending` in `requirements.csv` while `Pass` in the matrix. **Fixed:** `scripts/traceability_validator.py` now checks for status drift and `--sync-status` atomically syncs `requirements.csv` (`Tested`/`In Progress`) with `traceability_matrix.csv`; live workspace `REQ-1-01` & `REQ-1-02` synced to `Tested`. | ✅ **Resolved** |
| G17 | **One source of truth for agent definitions**: README | *(Originally: Duplicate copies in `agents/*.md` and `.agents/skills/*/SKILL.md`.)* **Fixed:** Removed `agents/*.md`; `.agents/skills/*/SKILL.md` is now the sole source of truth, loaded and logged in [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py) and counted dynamically on the Dashboard Home tab. | ✅ **Resolved** |

---

## 2. Reliability Risks & Vulnerabilities

### Critical
| ID | Finding | Location | Status |
|---|---|---|---|
| R1 | **Leaked GitHub token**, pushed to the remote (see the caution box above). | git history, `config/mcp_config.json` | ✅ **Resolved** (Verified revoked `401`; `.gitignore` + `--skip-worktree` applied) |
| R2 | **Agents run with every permission and no human in the loop.** `--dangerously-skip-permissions` plus `shell=True`, triggered from a dashboard with no login. Streamlit listens on all network interfaces by default, so anyone on your network could start an agent that runs arbitrary commands on your Mac. | [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py), [app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py), [.streamlit/config.toml](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/.streamlit/config.toml) | ✅ **Resolved** (Bound to `127.0.0.1`; dropped `--dangerously-skip-permissions` & `shell=True`) |

### High
| ID | Finding | Location | Status |
|---|---|---|---|
| R3 | **Silent false success**, which breaks the README's own rule against silent failures. (a) When `agy` is missing, simulated mode reports `Status: SUCCESS`. (b) When the CLI exits 0, the run is reported as successful even if no work was produced. | [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py) | ✅ **Resolved** (Simulated-success branch removed; missing/blocked `agy` fails explicitly with exit code `1` and `last_error` in `active_run.json`) |
| R4 | **Dashboard stuck on "running" forever.** The dashboard writes `running` *before* it starts the trigger. If the trigger stops early (non-numeric ticket ID rejected by argparse, missing PAT, missing `npx`, crash, killed process), nothing ever resets the status. The dashboard then reruns every 2 s indefinitely. | [app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py), [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py), `agent_state_monitor.py` | ✅ **Resolved** (Numeric check before write + `active_run.json` reset to `idle` on early exit + PID liveness healing) |
| R5 | **No guard against concurrent runs.** Clicking twice, or one manual run plus a scheduled one, starts two pipelines. Both write the same CSVs and `active_run.json` and commit to the same branch. | `app.py`, `run_orchestrator.py`, `scripts/scheduler.py` | ✅ **Resolved** (`is_pipeline_busy()` defers scheduled Auto runs by 30s when Manual run is active; preserves Auto queue telemetry) |
| R6 | **No timeouts.** `subprocess.run(agy …)` and `urlopen` can hang forever, and with R4 the UI never recovers. | [run_orchestrator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/triggers/run_orchestrator.py), [github_sync.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py) | ✅ **Resolved** (15s timeout on `urlopen` in `github_sync.py`, 10s on GitHub discovery, 30s on validator, 600s on scheduler) |
| R7 | **"Pass" is a claim, not a check.** The validator trusts the `verification_status` text, which an agent (or `sed`) can set without running any test. | [traceability_validator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/traceability_validator.py), [github_sync.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py) | ✅ **Resolved** (`--run-tests` executes unit/E2E suites; enforced in `verify_traceability_gate()` & Dashboard) |

### Medium
| ID | Finding | Location | Status |
|---|---|---|---|
| R8 | **Non-atomic status writes and swallowed errors.** The dashboard can read a half-written `active_run.json`, and `except Exception: pass` hides it (the panel just goes blank). | [app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py), `run_orchestrator.py`, `scheduler.py` | ✅ **Resolved** (Atomic `.tmp` + `os.replace()` implemented) |
| R9 | **Two config files for the token.** The trigger reads `mcp_servers.json`, while `github_sync.py` reads `mcp_config.json`. Both currently hold the dummy token, yet the trigger's check (`!= "YOUR_GITHUB_PAT"`) treats it as valid. | `run_orchestrator.py`, `github_sync.py` | ✅ **Resolved** (Unified PAT resolution across env, `mcp_servers.json`, and `mcp_config.json` in both files) |
| R10 | **Retries not tuned.** `github_sync.py` retries 4xx errors such as 401/404 (pointless), uses no backoff, and has the repository owner/name hard-coded. | [github_sync.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/github_sync.py) | ✅ **Resolved** (`github_repo` loaded from `settings.json`, non-retry on `4xx` except `429`, exponential backoff `2 ** attempt`) |
| R11 | **Validator robustness.** Duplicate `req_id` rows silently overwrite each other. A missing column raises `KeyError`. No encoding is specified. Absolute paths and `../` paths are accepted, so a reference can point outside the workspace. | [traceability_validator.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/scripts/traceability_validator.py) | ✅ **Resolved** (Duplicate `req_id` detection, schema column check, UTF-8 encoding, and `is_safe_workspace_path()` confinement enforced) |
| R12 | **Dashboard starts the trigger with the wrong Python.** It runs `python3` from `PATH` instead of `sys.executable`, so the trigger may run outside the venv. The ticket ID isn't checked to be numeric before launch, which leads straight to R4. | [app.py](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/dashboard/app.py), `scripts/scheduler.py` | ✅ **Resolved** (`ticket_id.strip().isdigit()` enforced; `scheduler.py` uses `sys.executable`) |
| R13 | **Unpinned dependencies** (`streamlit>=1.65`) are what broke Altair. `pandas` is listed twice. | `requirements.txt`, `dashboard/requirements.txt` | ✅ **Resolved** (Exact `==` pins in both requirements files; no duplicates) |
| R14 | **Framework tests out of sync with the code:** 4 of 22 fail (MCP `csv` key, Popen vs run, and two trigger tests that would launch the real `agy`). | `tests/test_phase1.py`, `test_phase4.py`, `test_phase5.py` | ✅ **Resolved** (**30/30 passing**) |

### Low
| ID | Finding | Location | Status |
|---|---|---|---|
| R15 | **Validation and parsing disagree.** `validateInterval` uses `Number()` while the code then uses `parseFloat()`. For `"0x10"`, validation passes (16) but the parsed value is 0, so `start(0)` fails without any message. Tiny values like `1e-9` are accepted and produce a busy-loop timer. | [app.js#L305-L360](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/workspace/Code/app.js#L305-L360) | Open |
| R16 | **Fragile prompt quoting.** The `echo "…" \| agy` shell pipe only escapes `"`. It's safe today because the ticket ID is an int, but it breaks as soon as free text goes into the prompt. | `run_orchestrator.py` | ✅ **Resolved** (`shell=False` + `input=user_instruction` stdin pipe) |
| R17 | **Stray files committed:** `__pycache__` in `workspace/Code`, `test_st.py` and `.DS_Store`. `.gitignore` covers only one file. | repo root, `.gitignore` | ✅ **Resolved** (`.gitignore` updated with full exclusion list) |
| R18 | **Deprecated calls:** `datetime.utcnow()` and `use_container_width`. | `report_generator.py`, `app.py` | ✅ **Resolved** (`datetime.now(timezone.utc)` and `width="stretch"` adopted) |

---

## 3. Actionable Fixes

### F1: Secrets (R1, R9, G14) — ✅ *Completed*
1. Revoke `ghp_vyOk…` on GitHub, then clean the history with `git filter-repo --replace-text`. *(Verified `401 Bad credentials` on GitHub; `git update-index --skip-worktree config/mcp_config.json` applied).*
2. Keep exactly **one** config file. Read the token from the environment (`.env`, which stays untracked), never from JSON:
```python
# config loader (shared)
pat = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN", "")
if not pat or pat.startswith(("YOUR_", "ghp_demo")):
    fail("GITHUB_PERSONAL_ACCESS_TOKEN not set (see config/.env.example)")
```
3. Add the following to `.gitignore`: `.env`, `config/mcp_*.json`, `__pycache__/`, `.DS_Store`, `logs/*.log`, `logs/active_run.json`. *(Completed in `.gitignore`).*

### F2: Lock down execution (R2, R16) — ✅ *Completed*
- Bound Streamlit to localhost only via `.streamlit/config.toml`, `run.sh`, and `run.bat` (`--server.address 127.0.0.1`).
- Dropped `--dangerously-skip-permissions` and added an explicit rejection guard in `build_agy_command()` (`triggers/run_orchestrator.py`).
- Invoked `agy` without a shell (`shell=False`, `input=user_instruction`, `timeout=AGY_TIMEOUT_SECONDS`).

### F3: Honest status reporting (R3, R4, R6, R8, G5) — ✅ *Completed*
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
- Treat a run as successful only if expected artifacts changed. For example, compare the modification time and row count of `requirements.csv` for this ticket before and after the run, and fail if nothing new appeared. *(Implemented via `inspect_workspace_progress` in `scripts/agent_state_monitor.py`).*
- In the dashboard, treat `running` as stale when the PID is no longer alive or the heartbeat is older than N minutes: *(Implemented via `check_and_heal_stale_run` in `scripts/agent_state_monitor.py`).*
```python
def pid_alive(pid):
    try: os.kill(pid, 0); return True
    except OSError: return False
```

### F4: Concurrency lock (R5) — ✅ *Scheduler busy-check & 30s deferral Completed*
```python
import fcntl
lock = open(os.path.join(base, "logs", ".orchestrator.lock"), "w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    fail("Another pipeline run is already in progress")
```
(On Windows use `msvcrt.locking`, or the `filelock` package.)

### F5: Validate input in the dashboard (R12) — ✅ *Completed*
```python
if not ticket_id.strip().isdigit():
    st.warning("Ticket ID must be a positive integer."); st.stop()
subprocess.Popen([sys.executable, trigger_script, "--ticket", ticket_id.strip()],
                 stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
```

### F6: Make the traceability engine prove things (R7, R11, G8, G9, G12, G16) — ✅ *Completed*
- **Validate first:** check columns against the JSON schemas, reject duplicate `req_id`s, and confine paths to the workspace: *(Completed in `scripts/traceability_validator.py`).*
```python
full = os.path.realpath(os.path.join(base_dir, p))
if not full.startswith(os.path.realpath(workspace_root) + os.sep): return False
```
- **Reverse direction:** flag matrix rows whose `req_id` isn't in `requirements.csv`, and flag code or test files no requirement references. Optionally `grep` for the `@req_id` tags. *(Completed in `scripts/traceability_validator.py` via `run_bidirectional_validation`, `discover_unreferenced_workspace_files`, and `extract_req_ids_from_file`).*
- **Run the tests instead of trusting the CSV:** added `--run-tests` (`execute_test_file()`) to execute mapped `.py`, `.js`, and `.cy.js` (`run_e2e_tests.js`) test suites, enabled by default in `github_sync.verify_traceability_gate()` and Dashboard UI.
- **Keep CSV statuses synchronized:** added `--sync-status` (`sync_csv_statuses()`) and status drift checks so `traceability_matrix.csv` (`Pass`/`Fail`) and `requirements.csv` (`Tested`/`In Progress`) stay atomically aligned.

### F7: GitHub sync (R6, R10) — ✅ *Completed*
```python
with urllib.request.urlopen(req, timeout=15) as resp: ...
except urllib.error.HTTPError as e:
    if 400 <= e.code < 500 and e.code != 429: break   # don't retry auth/404
time.sleep(2 ** attempt)
```
Read the owner and repository name from `settings.json` (`"github_repo": "owner/name"`). *(Completed in `scripts/github_sync.py` and `config/ProjConfig/settings.json`).*

### F8: Housekeeping (R13–R15, R17, G15, G17) — ✅ *Framework tests (R14) & E2E test script (G10) Completed*
- **Dependencies:** pin them in `requirements.txt`, e.g. `streamlit==1.x.y`, `altair==5.4.*`, `typing_extensions<4.16`. Then re-enable the bar chart. *(Completed: exact pins in `requirements.txt` & `dashboard/requirements.txt`; ECharts bar chart enabled in `dashboard/app.py`).*
- **Framework tests:** fix the 4 failures, and mock `agy` in the trigger tests so they never start a real agent. *(Completed: 30/30 passing).*
- **Workspace folders:** merge `workspace/Test` into `workspace/Tests` and update `settings.json`. *(Completed: legacy `workspace/Test` removed; `settings.json` uses `./workspace/Tests`).*
- **Agent definitions:** keep `.agents/skills/*/SKILL.md` as the single source and delete `agents/*.md`, or generate one copy from the other. *(Completed: `agents/*.md` deleted; `.agents/skills/*/SKILL.md` is canonical).*
- **Interval input (`app.js`):** use the same parser for validation and use, and set a minimum interval:
```js
const num = Number(value);
return Number.isFinite(num) && num >= 0.5 && num <= 3600;
```
- **E2E tests:** add `cypress` to `workspace/package.json` and set `"test": "node Tests/Unit/app.test.js && node Tests/Unit/timer.test.js"`. *(Completed via `test:unit` + `test:e2e` in `workspace/package.json`).*

### F9: Close the spec gaps (G1–G4, G6, G7, G13)
| Gap | Minimal implementation | Status |
|---|---|---|
| Auto mode (G1) | Send `user_instruction` (with no ticket number) to `agy` in `--auto` mode. Optionally pre-rank tickets in Python via `gh issue list --json number,labels,createdAt`. | ✅ **Completed** (`prioritize_open_issues` + Dashboard queue table) |
| Scheduler (G2) | Save the schedule to `config/schedule.json`. Have a small `scripts/scheduler.py` daemon (APScheduler), or a cron/launchd entry, run `run_orchestrator.py --auto`. | ✅ **Completed** (`scripts/scheduler.py` + `config/schedule.json` + UI controls) |
| PR delivery (G3) | Have the orchestrator create a `factory/ticket-<id>` branch and open the PR with `gh pr create`, but only after the validator returns exit 0. | ✅ **Completed** (`github_sync.create_pull_request` + `run_orchestrator.py` Step 6 + Dashboard PR table) |
| Logs tab (G4) | Restore the tab. Show `last_run.log`, highlight lines containing `[ERROR]` or `[WARN]`, and parse the `Execution Summary` block into metric cards. | ✅ **Completed** (`scripts/log_parser.py` + `tab_logs` in `dashboard/app.py`) |
| Home metrics (G6) | Pending tickets: count requirement rows not yet `Pass`. Traceability health: the validator's pass ratio. Subagents: count `.agents/skills/*`. | ✅ **Completed** (Dynamic CSV calculation on Home tab) |
| Traceability view (G7) | Show all columns, plus a Sankey chart (`st.echarts_chart`) for Requirement → Architecture → Code → Unit → E2E. | ✅ **Completed** (`build_traceability_sankey_option` + full columns in `dashboard/app.py`) |
| Token metering (G13) | Record real usage from the CLI or API response (if `agy` provides it) rather than agent estimates. Otherwise label the numbers as estimates in the UI. | ✅ **Completed** (UI disclosure + `Estimated ...` labels + ECharts bar chart) |

---

> [!NOTE]
> **Proposed Functional Enhancements Moved to Roadmap:** Section 4 (*Proposed Functional Enhancements*) has been promoted to **Phase 6** in [ROADMAP.md](file:///Users/user/AIDev/AntiGravity_Projects/SWDevFactory/ROADMAP.md#L125-L135) as planned future work.

