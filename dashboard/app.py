import streamlit as st
import os
import sys
import json
import subprocess
import pandas as pd

# Setup page configuration
st.set_page_config(
    page_title="Multi-Agent Software Factory",
    page_icon="🤖",
    layout="wide"
)

# Utility: Load global paths from settings.json
@st.cache_data
def load_settings():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    settings_path = os.path.join(base_dir, 'config', 'ProjConfig', 'settings.json')
    try:
        with open(settings_path, 'r') as f:
            settings = json.load(f)
            # Add base_dir to settings for absolute path resolution later
            settings['base_dir'] = base_dir
            return settings
    except Exception as e:
        st.error(f"Failed to load settings.json: {e}")
        return None

settings = load_settings()

st.title("🏭 Multi-Agent Software Factory Dashboard")
st.markdown("Welcome to the control plane for your autonomous software factory. Navigate using the tabs below to monitor agents, trigger workflows, and view bidirectional traceability.")

if not settings:
    st.stop()

# Define core views using Streamlit Tabs
tab_home, tab_job_control, tab_traceability, tab_analytics, tab_logs = st.tabs([
    "🏠 Home", 
    "⚙️ Job Control", 
    "🔗 Traceability Matrix", 
    "💰 Token Analytics",
    "📋 System Logs"
])

with tab_home:
    st.header("Factory Overview")
    st.info("The factory is currently online. Use the Job Control tab to trigger the Orchestrator, or view the Traceability Matrix to inspect output.")

    import sys as _sys_home
    _scripts_dir_home = os.path.join(settings['base_dir'], 'scripts')
    if _scripts_dir_home not in _sys_home.path:
        _sys_home.path.insert(0, _scripts_dir_home)
    import agent_state_monitor

    # Live Active Run Tracking with PID liveness healing (G5, R4)
    active_run_path = os.path.join(settings['base_dir'], 'logs', 'active_run.json')
    should_auto_refresh = False
    active_run = agent_state_monitor.check_and_heal_stale_run(active_run_path=active_run_path)

    if active_run:
        try:
            if active_run.get('status') == 'running':
                st.subheader("🏃‍♂️ Live Execution Tracking")
                run_mode = (active_run.get('mode') or 'manual').upper()
                raw_ticket = str(active_run.get('ticket', ''))
                ticket_title = active_run.get('ticket_title', '')
                branch_name = active_run.get('branch') or (f"factory/ticket-{raw_ticket}" if raw_ticket.isdigit() else "Pending...")
                if raw_ticket.isdigit():
                    target_label = f"Ticket #{raw_ticket}" + (f" — {ticket_title}" if ticket_title else "")
                else:
                    target_label = raw_ticket or "Auto-Prioritizing..."
                st.write(f"**Mode:** `{run_mode}` | **Target:** {target_label} | **Branch:** `{branch_name}`")
                st.write(f"**Active Subagent:** {active_run.get('current_agent')}")
                st.progress(active_run.get('progress', 0) / 100.0)
                st.code(active_run.get('message'))
                # Auto-refresh mechanism deferred to the end of the script
                should_auto_refresh = True
            else:
                st.success("All pipelines are currently idle. System is ready for the next job.")
                if active_run.get('last_ticket'):
                    last_mode = (active_run.get('last_mode') or 'manual').upper()
                    last_t = active_run.get('last_ticket')
                    last_title = active_run.get('last_ticket_title') or ''
                    last_res = active_run.get('last_result', 'SUCCESS')
                    last_branch = active_run.get('last_branch') or f"factory/ticket-{last_t}"
                    last_pr_status = active_run.get('last_pr_status', 'N/A')
                    last_pr_url = active_run.get('last_pr_url', '')
                    pr_summary = f"`{last_pr_status}`" + (f" ({last_pr_url})" if last_pr_url else "")
                    st.caption(
                        f"**Last Run ({last_mode}):** Ticket #{last_t} "
                        f"{f'({last_title}) ' if last_title else ''}— `{last_res}` | "
                        f"**Branch:** `{last_branch}` | **PR Delivery:** {pr_summary}"
                    )
        except Exception:
            pass
    else:
        st.success("All pipelines are currently idle. System is ready for the next job.")

    # Render Live 6-Stage Subagent State Monitor (G5: disk-backed artifact verification per stage)
    monitored_ticket = (
        active_run.get('ticket')
        if active_run.get('status') == 'running'
        else (active_run.get('last_ticket') or "1")
    )
    stage_rows = active_run.get('stages')
    if not stage_rows and str(monitored_ticket).isdigit():
        stage_rows = agent_state_monitor.inspect_workspace_progress(
            monitored_ticket, base_dir=settings['base_dir']
        ).get('stages', [])

    if stage_rows:
        with st.expander(
            f"🤖 Subagent Stage Monitor (Ticket #{monitored_ticket} — Disk-Verified State)",
            expanded=(active_run.get('status') == 'running'),
        ):
            status_icons = {
                "completed": "✅ Completed",
                "running": "🏃 Running",
                "pending": "⏳ Pending",
                "failed": "❌ Failed",
            }
            display_stages = [
                {
                    "Stage": idx + 1,
                    "Subagent": s.get("agent"),
                    "State": status_icons.get(s.get("status", "pending"), s.get("status", "pending")),
                    "Progress %": f"{s.get('progress_weight', 0)}%",
                    "Verified Workspace Artifact / Detail": s.get("detail", ""),
                }
                for idx, s in enumerate(stage_rows)
            ]
            st.dataframe(pd.DataFrame(display_stages), hide_index=True, width="stretch")

    # If the most recent run (or active run) was an AUTO prioritization run, show the ranked queue
    if active_run.get('prioritization_queue'):
        with st.expander("📊 Latest Auto-Prioritization Queue Ranking", expanded=(active_run.get('status') == 'running')):
            st.dataframe(pd.DataFrame(active_run['prioritization_queue']), width="stretch")

    # Display Pull Request Deliveries from logs/pull_requests.json if present
    pr_manifest_path = os.path.join(settings['base_dir'], 'logs', 'pull_requests.json')
    if os.path.exists(pr_manifest_path):
        try:
            with open(pr_manifest_path, 'r', encoding='utf-8') as f:
                pr_records = json.load(f)
            if isinstance(pr_records, list) and pr_records:
                with st.expander("🔀 Pull Request Deliveries (`factory/ticket-<id>`)", expanded=False):
                    display_cols = ["ticket_id", "head_branch", "base_branch", "status", "delivery_method", "pr_url", "created_at"]
                    df_prs = pd.DataFrame(pr_records)
                    avail_cols = [c for c in display_cols if c in df_prs.columns]
                    st.dataframe(df_prs[avail_cols], width="stretch")
        except Exception:
            pass
    
    st.markdown("---")
    # Compute live KPI metrics from workspace CSVs
    req_csv_home = os.path.join(settings['base_dir'], settings['paths']['requirements_csv'])
    trace_csv_home = os.path.join(settings['base_dir'], settings['paths']['traceability_csv'])
    pending_tickets_val = "--"
    trace_health_val = "--"
    try:
        if os.path.exists(req_csv_home) and os.path.exists(trace_csv_home):
            _df_r = pd.read_csv(req_csv_home)
            _df_t = pd.read_csv(trace_csv_home)
            _merged = pd.merge(_df_r, _df_t, on="req_id", how="left")
            total_r = len(_merged)
            passed_r = int((_merged['verification_status'] == 'Pass').sum()) if total_r > 0 else 0
            trace_health_val = f"{int(round((passed_r / total_r) * 100))}%" if total_r > 0 else "0%"
            # Count distinct github_issue_id that have any requirement not yet 'Tested'
            incomplete_issues = _merged[_merged['status'] != 'Tested']['github_issue_id'].nunique()
            pending_tickets_val = str(incomplete_issues)
    except Exception:
        pass

    import glob as _glob_home
    _skill_files = _glob_home.glob(os.path.join(settings['base_dir'], '.agents', 'skills', '*_agent', 'SKILL.md'))
    subagent_count = sum(
        1 for p in _skill_files
        if os.path.basename(os.path.dirname(p)) != 'orchestrator_agent'
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric(label="Configured Subagents", value=str(subagent_count))
    with col2:
        st.metric(label="Pending Tickets", value=pending_tickets_val)
    with col3:
        st.metric(label="Traceability Health", value=trace_health_val)

with tab_job_control:
    st.header("⚙️ Job Control")
    st.markdown("Manually trigger the factory for a specific ticket or configure the auto-triage scheduler.")
    
    col_manual, col_auto = st.columns(2)
    
    with col_manual:
        st.subheader("Manual Trigger")
        
        # Display persisted manual trigger message so it isn't lost on refresh
        if 'manual_trigger_msg' in st.session_state:
            st.success(st.session_state['manual_trigger_msg'])
            
        ticket_id = st.text_input("GitHub Issue ID", placeholder="e.g., 123")
        
        if st.button("🚀 Run Factory on Ticket"):
            if ticket_id.strip().isdigit():
                trigger_script = os.path.join(settings['base_dir'], 'triggers', 'run_orchestrator.py')
                try:
                    # Pre-emptively write the active_run.json to avoid a race condition
                    active_run_path = os.path.join(settings['base_dir'], 'logs', 'active_run.json')
                    os.makedirs(os.path.dirname(active_run_path), exist_ok=True)
                    with open(active_run_path, 'w', encoding='utf-8') as f:
                        json.dump({
                            "status": "running",
                            "mode": "manual",
                            "ticket": ticket_id.strip(),
                            "current_agent": "Orchestrator Booting",
                            "progress": 5,
                            "message": "Initializing pipeline..."
                        }, f)

                    # Run in background so Streamlit can render live updates
                    log_file_path = os.path.join(settings['base_dir'], 'logs', 'last_run.log')
                    with open(log_file_path, 'w', encoding='utf-8') as f:
                        subprocess.Popen(
                            ['python3', trigger_script, '--ticket', ticket_id.strip()],
                            stdout=f, stderr=subprocess.STDOUT
                        )
                    st.session_state['manual_trigger_msg'] = f"Factory triggered for ticket #{ticket_id.strip()}! Switch to the Home tab to see Live Tracking."
                    
                    # Force an immediate rerun to kick off the Home tab's auto-refresh loop
                    st.rerun()       
                except Exception as e:
                    st.error(f"Execution failed: {str(e)}")
            else:
                st.warning("Please enter a valid numeric Ticket ID.")
                

    with col_auto:
        st.subheader("Auto-Triage & Scheduler")
        if 'auto_trigger_msg' in st.session_state:
            st.success(st.session_state['auto_trigger_msg'])

        if st.button("🤖 Run Auto-Prioritization Now"):
            trigger_script = os.path.join(settings['base_dir'], 'triggers', 'run_orchestrator.py')
            try:
                active_run_path = os.path.join(settings['base_dir'], 'logs', 'active_run.json')
                os.makedirs(os.path.dirname(active_run_path), exist_ok=True)
                with open(active_run_path, 'w', encoding='utf-8') as f:
                    json.dump({
                        "status": "running",
                        "mode": "auto",
                        "ticket": "Auto-Prioritizing...",
                        "current_agent": "Orchestrator (Auto-Triage)",
                        "progress": 5,
                        "message": "Fetching and scoring open GitHub issues..."
                    }, f)

                log_file_path = os.path.join(settings['base_dir'], 'logs', 'last_run.log')
                with open(log_file_path, 'w', encoding='utf-8') as f:
                    subprocess.Popen(
                        ['python3', trigger_script, '--auto'],
                        stdout=f, stderr=subprocess.STDOUT
                    )
                st.session_state['auto_trigger_msg'] = "Auto-Prioritization triggered! Switch to the Home tab to see Live Tracking."
                st.rerun()
            except Exception as e:
                st.error(f"Auto-Prioritization execution failed: {str(e)}")

        st.markdown("---")
        import sys as _sys
        scripts_dir = os.path.join(settings['base_dir'], 'scripts')
        if scripts_dir not in _sys.path:
            _sys.path.insert(0, scripts_dir)
        import scheduler as job_scheduler

        schedule_cfg_path = os.path.join(settings['base_dir'], 'config', 'schedule.json')
        current_sched = job_scheduler.load_schedule_config(config_path=schedule_cfg_path)
        daemon_pid = job_scheduler.get_daemon_pid()

        # If schedule is enabled in config, ensure background daemon is running
        if current_sched.get("enabled") and not daemon_pid:
            try:
                daemon_pid = job_scheduler.start_scheduler_daemon(config_path=schedule_cfg_path)
            except Exception:
                daemon_pid = None

        interval_options = list(job_scheduler.INTERVAL_OPTIONS.keys())
        default_idx = (
            interval_options.index(current_sched.get("interval_label"))
            if current_sched.get("interval_label") in interval_options
            else 1
        )
        schedule_interval = st.selectbox("Run frequency", interval_options, index=default_idx)

        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            if st.button("💾 Save Schedule"):
                updated_sched = job_scheduler.configure_schedule(
                    schedule_interval, enabled=True, config_path=schedule_cfg_path
                )
                daemon_pid = job_scheduler.start_scheduler_daemon(config_path=schedule_cfg_path)
                st.success(
                    f"Schedule '{schedule_interval}' saved to config/schedule.json and activated "
                    f"(Daemon PID: {daemon_pid})!"
                )
                current_sched = updated_sched
        with btn_col2:
            if current_sched.get("enabled"):
                if st.button("⏹️ Disable Schedule"):
                    current_sched["enabled"] = False
                    current_sched["next_run_at"] = None
                    job_scheduler.save_schedule_config(current_sched, config_path=schedule_cfg_path)
                    job_scheduler.stop_scheduler_daemon()
                    daemon_pid = None
                    st.info("Automated schedule disabled and background daemon stopped.")

        # Render live schedule status summary
        if current_sched.get("enabled"):
            st.info(
                f"**Status:** Active (PID: `{daemon_pid or 'starting'}`)  \n"
                f"**Frequency:** `{current_sched.get('interval_label')}`  \n"
                f"**Next Run (UTC):** `{current_sched.get('next_run_at')}`  \n"
                f"**Last Run (UTC):** `{current_sched.get('last_run_at') or 'None yet'}` "
                f"(`{current_sched.get('last_status', 'N/A')}` | Runs: `{current_sched.get('run_count', 0)}`)"
            )
        else:
            st.caption(
                f"Scheduler is currently **Disabled**. "
                f"Last run: `{current_sched.get('last_run_at') or 'Never'}` "
                f"(`{current_sched.get('last_status', 'Never run')}`)."
            )

with tab_traceability:
    st.header("🔗 Bidirectional Traceability Matrix")
    st.markdown("Live view of the requirements and their bidirectional traceability through architecture, source code (`@req_id`), unit tests, and E2E black-box tests.")

    req_csv_path = os.path.join(settings['base_dir'], settings['paths']['requirements_csv'])
    trace_csv_path = os.path.join(settings['base_dir'], settings['paths']['traceability_csv'])

    try:
        if os.path.exists(req_csv_path) and os.path.exists(trace_csv_path):
            df_req = pd.read_csv(req_csv_path)
            df_trace = pd.read_csv(trace_csv_path)

            # Merge for a comprehensive end-to-end view
            df_merged = pd.merge(df_req, df_trace, on="req_id", how="left")

            import sys as _sys_trace
            _scripts_dir_trace = os.path.join(settings['base_dir'], 'scripts')
            if _scripts_dir_trace not in _sys_trace.path:
                _sys_trace.path.insert(0, _scripts_dir_trace)
            import traceability_validator as tv_ui

            # 1. Bidirectional Audit Summary Cards (G8)
            audit_res = tv_ui.run_bidirectional_validation(base_dir=settings['base_dir'])
            t_col1, t_col2, t_col3, t_col4 = st.columns(4)
            t_col1.metric("Mapped Requirements", f"{audit_res['req_count']}", border=True)
            t_col2.metric("@req_id Code Coverage", f"{len(audit_res['annotated_reqs'])}/{audit_res['req_count']}", border=True)
            t_col3.metric("Verified Workspace Files", f"{audit_res['referenced_files_count']}", border=True)
            t_col4.metric(
                "Bidirectional Gate",
                "PASSED" if audit_res["passed"] else f"FAILED ({len(audit_res['errors'])})",
                border=True,
            )

            # 2. Interactive End-to-End Traceability Sankey Flow Diagram (G7)
            st.subheader("End-to-End Traceability Flow (Sankey Diagram)")
            st.caption("Visualizing links across **GitHub Ticket → Requirement → Architecture Blueprint → Source Code → Unit Tests → E2E Tests**.")
            sankey_option = tv_ui.build_traceability_sankey_option(
                df_req.to_dict(orient="records"),
                df_trace.to_dict(orient="records"),
            )
            st.echarts_chart(sankey_option, height=400)

            # 3. Full-Column Interactive Traceability Table (G7: includes unit_test_files and sw_test_case_id)
            st.subheader("Complete Traceability Matrix Table")
            full_trace_cols = [
                'req_id',
                'github_issue_id',
                'title',
                'priority',
                'status',
                'architecture_doc_ref',
                'source_code_files',
                'unit_test_files',
                'sw_test_case_id',
                'verification_status',
            ]
            avail_trace_cols = [c for c in full_trace_cols if c in df_merged.columns]
            st.dataframe(
                df_merged[avail_trace_cols],
                hide_index=True,
                width="stretch",
            )

            # 4. Traceability Engine Validator Trigger
            st.subheader("Traceability Engine Validator")
            st.markdown("Run the strict bidirectional validation script to mathematically prove forward coverage, `@req_id` annotations, live test execution, and zero orphaned/unreferenced files.")
            val_col1, val_col2 = st.columns(2)
            with val_col1:
                run_live_tests = st.checkbox("Execute live unit & E2E tests (--run-tests)", value=True)
            with val_col2:
                sync_csv_status = st.checkbox("Sync CSV statuses (--sync-status)", value=False)
            if st.button("🔍 Run Traceability Validator"):
                val_script = os.path.join(settings['base_dir'], 'scripts', 'traceability_validator.py')
                val_cmd = [sys.executable, val_script]
                if run_live_tests:
                    val_cmd.append('--run-tests')
                if sync_csv_status:
                    val_cmd.append('--sync-status')
                val_result = subprocess.run(val_cmd, capture_output=True, text=True)
                if val_result.returncode == 0:
                    st.success("Traceability Matrix is 100% Valid!")
                    st.code(val_result.stdout)
                else:
                    st.error("Traceability Matrix Validation Failed.")
                    st.code(val_result.stderr)
        else:
            st.warning("CSV Data stores not found. Run the factory to generate data.")
    except Exception as e:
        st.error(f"Error loading CSV data: {str(e)}")

with tab_analytics:
    st.header("💰 Token & Cost Analytics")
    st.markdown("Track estimated LLM token consumption and estimated costs across all subagents.")
    st.info(
        "Note: Token counts and costs recorded in `logs/token_usage.csv` are "
        "agent-reported estimates rather than provider-metered API billing."
    )

    _scripts_dir_analytics = os.path.join(settings['base_dir'], 'scripts')
    if _scripts_dir_analytics not in sys.path:
        sys.path.insert(0, _scripts_dir_analytics)
    import log_parser as _log_parser_analytics

    token_log_path = os.path.join(settings['base_dir'], 'logs', 'token_usage.csv')

    if os.path.exists(token_log_path):
        try:
            df_tokens = pd.read_csv(token_log_path)

            # Calculate totals
            total_prompt = df_tokens['prompt_tokens'].sum()
            total_completion = df_tokens['completion_tokens'].sum()
            total_cost = df_tokens['estimated_cost'].sum()

            col1, col2, col3 = st.columns(3)
            col1.metric("Estimated Prompt Tokens", f"{total_prompt:,}")
            col2.metric("Estimated Completion Tokens", f"{total_completion:,}")
            col3.metric("Estimated Total Cost", f"${total_cost:,.4f}")

            st.subheader("Estimated Consumption per Subagent")

            # Group by subagent
            df_grouped = df_tokens.groupby('subagent_name').agg({
                'prompt_tokens': 'sum',
                'completion_tokens': 'sum',
                'estimated_cost': 'sum'
            }).reset_index()

            if not df_grouped.empty:
                st.echarts_chart(
                    _log_parser_analytics.build_token_analytics_chart_option(
                        df_grouped.to_dict("records")
                    ),
                    height=320,
                )

            st.dataframe(df_grouped, width="stretch")

            st.subheader("Raw Token Estimate Logs")
            st.dataframe(df_tokens, width="stretch")

        except Exception as e:
            st.error(f"Error parsing token usage logs: {str(e)}")
    else:
        st.info("No token usage data found yet. Trigger a workflow to generate token logs.")

with tab_logs:
    st.header("📋 Agent State & Log Monitor")
    st.markdown("Monitor pipeline execution summaries, error and warning diagnostics, scheduled job history, and GitHub sync fallbacks.")

    import sys as _sys_logs
    _scripts_dir_logs = os.path.join(settings['base_dir'], 'scripts')
    if _scripts_dir_logs not in _sys_logs.path:
        _sys_logs.path.insert(0, _scripts_dir_logs)
    import log_parser

    last_run_log_path = os.path.join(settings['base_dir'], 'logs', 'last_run.log')
    scheduler_log_path = os.path.join(settings['base_dir'], 'logs', 'scheduler.log')
    log_file_path = os.path.join(settings['base_dir'], 'logs', 'github_sync_errors.log')

    last_run_raw = log_parser.read_log_file(last_run_log_path)
    last_run_analysis = log_parser.analyze_log_content(last_run_raw)
    exec_summary = last_run_analysis["summary"]

    # 1. Execution Summary Metric Cards (parsed from logs/last_run.log)
    st.subheader("Latest Execution Summary")
    if exec_summary.get("has_summary"):
        s_col1, s_col2, s_col3, s_col4 = st.columns(4)
        status_label = exec_summary.get("status", "N/A").split("(")[0].strip()
        s_col1.metric("Run Status", status_label, border=True)
        s_col2.metric("Trigger Mode", exec_summary.get("trigger_mode", "N/A"), border=True)
        s_col3.metric("Feature Branch", exec_summary.get("feature_branch", "N/A"), border=True)
        s_col4.metric(
            "Diagnostics",
            f"{last_run_analysis['error_count']} Err / {last_run_analysis['warning_count']} Warn",
            border=True,
        )

        with st.container(border=True):
            st.markdown(
                f"**Processed Ticket:** {exec_summary.get('processed_ticket', 'N/A')}  \n"
                f"**Pull Request:** `{exec_summary.get('pull_request', 'N/A')}`  \n"
                f"**Next Steps:** {exec_summary.get('next_steps', 'N/A')}"
            )
    else:
        st.info("No structured `Execution Summary` found in `logs/last_run.log` yet. Trigger a manual or auto run to populate metrics.")

    # 2. Error & Warning Diagnostic Highlights
    if last_run_analysis["error_count"] > 0:
        st.error(f"🚨 {last_run_analysis['error_count']} Error(s) Detected in Latest Pipeline Run")
        st.code("\n".join(last_run_analysis["error_lines"]), language="log")
    if last_run_analysis["warning_count"] > 0:
        st.warning(f"⚠️ {last_run_analysis['warning_count']} Warning(s) / Fallback(s) Detected in Latest Pipeline Run")
        st.code("\n".join(last_run_analysis["warning_lines"]), language="log")
    if last_run_raw.strip() and last_run_analysis["error_count"] == 0 and last_run_analysis["warning_count"] == 0:
        st.success("Zero errors or warnings detected in the latest pipeline execution log.")

    st.markdown("---")

    # 3. Detailed Log Streams: Pipeline (last_run.log), Scheduler (scheduler.log), GitHub Sync (github_sync_errors.log)
    log_subtab_pipeline, log_subtab_scheduler, log_subtab_github = st.tabs([
        "🚀 Pipeline Log (`last_run.log`)",
        "⏰ Scheduler Log (`scheduler.log`)",
        "🔄 GitHub Sync Fallbacks (`github_sync_errors.log`)",
    ])

    with log_subtab_pipeline:
        filter_mode = st.segmented_control(
            "Filter log lines",
            options=["All Lines", "Errors & Warnings Only", "Errors Only"],
            default="All Lines",
            key="last_run_filter_mode",
        ) or "All Lines"

        if last_run_raw.strip():
            filtered_output = log_parser.filter_log_lines(last_run_raw, filter_mode=filter_mode)
            if filtered_output.strip():
                st.code(filtered_output, language="log")
            else:
                st.info(f"No lines matching filter `{filter_mode}`.")
            if st.button("🗑️ Clear Pipeline Log", key="clear_last_run_log"):
                open(last_run_log_path, 'w', encoding='utf-8').close()
                st.rerun()
        else:
            st.info("`logs/last_run.log` is empty or has not been generated yet.")

    with log_subtab_scheduler:
        scheduler_raw = log_parser.read_log_file(scheduler_log_path)
        sched_analysis = log_parser.analyze_log_content(scheduler_raw)
        if scheduler_raw.strip():
            st.caption(
                f"**Total Entries:** `{sched_analysis['total_lines']}` | "
                f"**Errors:** `{sched_analysis['error_count']}` | "
                f"**Warnings/Deferrals:** `{sched_analysis['warning_count']}`"
            )
            if sched_analysis["error_count"] > 0:
                st.error("Scheduler Errors Detected:")
                st.code("\n".join(sched_analysis["error_lines"]), language="log")
            if sched_analysis["warning_count"] > 0:
                st.warning("Scheduler Warnings / Deferrals:")
                st.code("\n".join(sched_analysis["warning_lines"]), language="log")
            st.code(scheduler_raw, language="log")
            if st.button("🗑️ Clear Scheduler Log", key="clear_scheduler_log"):
                open(scheduler_log_path, 'w', encoding='utf-8').close()
                st.rerun()
        else:
            st.info("`logs/scheduler.log` has no entries yet. Save or run a schedule in the Job Control tab to generate scheduler logs.")

    with log_subtab_github:
        if os.path.exists(log_file_path):
            with open(log_file_path, 'r', encoding='utf-8', errors='replace') as f:
                logs = f.read()
            if logs.strip():
                st.error("GitHub Sync Fallbacks Detected!")
                st.code(logs, language="log")
                if st.button("Clear Error Logs"):
                    open(log_file_path, 'w', encoding='utf-8').close()
                    st.rerun()
            else:
                st.success("No GitHub sync errors detected. All systems healthy.")
        else:
            st.info("Log file not found. System hasn't generated errors yet.")

# --- Auto-Refresh Engine ---
# Executed at the very end to ensure all tabs are fully rendered before we sleep/rerun.
if 'should_auto_refresh' in locals() and should_auto_refresh:
    import time
    time.sleep(2)
    st.rerun()
