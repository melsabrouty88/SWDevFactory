#!/usr/bin/env python3
"""
Multi-Agent Software Factory - Automated Job Scheduler

Manages persistent schedule configuration (config/schedule.json) and executes
background auto-triage runs (`triggers/run_orchestrator.py --auto`) on schedule.
"""

import argparse
import json
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SCHEDULE_CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'schedule.json')
SCHEDULER_PID_PATH = os.path.join(BASE_DIR, 'logs', 'scheduler.pid')
SCHEDULER_LOG_PATH = os.path.join(BASE_DIR, 'logs', 'scheduler.log')
ACTIVE_RUN_PATH = os.path.join(BASE_DIR, 'logs', 'active_run.json')
LAST_RUN_LOG_PATH = os.path.join(BASE_DIR, 'logs', 'last_run.log')
TRIGGER_SCRIPT_PATH = os.path.join(BASE_DIR, 'triggers', 'run_orchestrator.py')

INTERVAL_OPTIONS = {
    "Every 15 minutes": 900,
    "Every 1 hour": 3600,
    "Every 4 hours": 14400,
    "Daily at midnight": 86400,
}

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("JobScheduler")


def default_schedule_config():
    return {
        "enabled": False,
        "interval_label": "Every 1 hour",
        "interval_seconds": 3600,
        "updated_at": None,
        "last_run_at": None,
        "next_run_at": None,
        "last_status": "Never run",
        "run_count": 0,
    }


def load_schedule_config(config_path=SCHEDULE_CONFIG_PATH):
    """Loads schedule configuration from disk, returning defaults if missing or corrupt."""
    cfg = default_schedule_config()
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    cfg.update(loaded)
        except Exception as e:
            logger.warning(f"Failed to read {config_path}, using default schedule: {e}")
    return cfg


def save_schedule_config(cfg, config_path=SCHEDULE_CONFIG_PATH):
    """Atomically saves the schedule configuration to disk."""
    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    tmp_path = f"{config_path}.tmp"
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp_path, config_path)
    return cfg


def compute_next_run_iso(interval_label, interval_seconds, now=None):
    """Computes the next scheduled execution timestamp in ISO-8601 UTC."""
    if now is None:
        now = datetime.now(timezone.utc)

    if interval_label == "Daily at midnight":
        tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return tomorrow.isoformat()

    seconds = int(interval_seconds or INTERVAL_OPTIONS.get(interval_label, 3600))
    return (now + timedelta(seconds=seconds)).isoformat()


def _resolve_scheduler_log_path(config_path=SCHEDULE_CONFIG_PATH):
    """Returns SCHEDULER_LOG_PATH for default config, or a sibling scheduler.log for test configs."""
    if os.path.abspath(config_path) == os.path.abspath(SCHEDULE_CONFIG_PATH):
        return SCHEDULER_LOG_PATH
    return os.path.join(os.path.dirname(os.path.abspath(config_path)), "scheduler.log")


def log_scheduler_event(message, level="INFO", config_path=SCHEDULE_CONFIG_PATH):
    """Appends a timestamped event line to `logs/scheduler.log`."""
    log_path = _resolve_scheduler_log_path(config_path=config_path)
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] [{level}] {message}\n")
    except Exception:
        pass


def configure_schedule(interval_label, enabled=True, config_path=SCHEDULE_CONFIG_PATH):
    """Updates and persists the schedule configuration."""
    if interval_label not in INTERVAL_OPTIONS:
        raise ValueError(f"Unsupported schedule interval: {interval_label}. Valid options: {list(INTERVAL_OPTIONS.keys())}")

    cfg = load_schedule_config(config_path=config_path)
    now = datetime.now(timezone.utc)
    interval_seconds = INTERVAL_OPTIONS[interval_label]

    cfg["enabled"] = bool(enabled)
    cfg["interval_label"] = interval_label
    cfg["interval_seconds"] = interval_seconds
    cfg["updated_at"] = now.isoformat()
    cfg["next_run_at"] = compute_next_run_iso(interval_label, interval_seconds, now=now) if enabled else None

    saved = save_schedule_config(cfg, config_path=config_path)
    log_scheduler_event(
        f"Schedule configured: interval='{interval_label}' ({interval_seconds}s), enabled={bool(enabled)}, next_run_at={saved['next_run_at']}",
        level="INFO",
        config_path=config_path,
    )
    return saved


def is_pid_alive(pid):
    """Checks whether a process with the given PID is currently alive."""
    if not pid or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def get_daemon_pid(pid_path=SCHEDULER_PID_PATH):
    """Returns the active scheduler daemon PID if running, otherwise None."""
    if not os.path.exists(pid_path):
        return None
    try:
        with open(pid_path, 'r', encoding='utf-8') as f:
            pid = int(f.read().strip())
        if is_pid_alive(pid):
            return pid
    except Exception:
        pass
    return None


def start_scheduler_daemon(config_path=SCHEDULE_CONFIG_PATH, pid_path=SCHEDULER_PID_PATH):
    """Spawns the background scheduler daemon if not already running."""
    existing_pid = get_daemon_pid(pid_path=pid_path)
    if existing_pid:
        return existing_pid

    os.makedirs(os.path.dirname(SCHEDULER_LOG_PATH), exist_ok=True)
    with open(SCHEDULER_LOG_PATH, 'a', encoding='utf-8') as log_f:
        proc = subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), '--daemon', '--config', config_path],
            stdout=log_f,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    os.makedirs(os.path.dirname(pid_path), exist_ok=True)
    with open(pid_path, 'w', encoding='utf-8') as pf:
        pf.write(str(proc.pid))

    return proc.pid


def stop_scheduler_daemon(pid_path=SCHEDULER_PID_PATH):
    """Stops the background scheduler daemon if running."""
    pid = get_daemon_pid(pid_path=pid_path)
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    if os.path.exists(pid_path):
        try:
            os.remove(pid_path)
        except OSError:
            pass
    return pid


def is_pipeline_busy(active_run_path=ACTIVE_RUN_PATH):
    """Returns True if an orchestrator pipeline is currently marked as 'running'."""
    if not os.path.exists(active_run_path):
        return False
    try:
        with open(active_run_path, 'r', encoding='utf-8') as f:
            state = json.load(f)
        return state.get("status") == "running"
    except Exception:
        return False


def is_schedule_due(cfg, now=None):
    """Determines whether a scheduled job is due for execution."""
    if not cfg.get("enabled"):
        return False
    next_run_str = cfg.get("next_run_at")
    if not next_run_str:
        return True
    if now is None:
        now = datetime.now(timezone.utc)
    try:
        next_run_dt = datetime.fromisoformat(next_run_str)
        if next_run_dt.tzinfo is None:
            next_run_dt = next_run_dt.replace(tzinfo=timezone.utc)
        return now >= next_run_dt
    except Exception:
        return True


def execute_scheduled_run(config_path=SCHEDULE_CONFIG_PATH, trigger_script=TRIGGER_SCRIPT_PATH):
    """Executes `run_orchestrator.py --auto` and updates `schedule.json` metadata."""
    cfg = load_schedule_config(config_path=config_path)
    now = datetime.now(timezone.utc)

    if is_pipeline_busy():
        msg = "Pipeline is currently busy (e.g. Manual Run in progress); deferring scheduled Auto Run by 30s."
        logger.info(msg)
        log_scheduler_event(msg, level="WARNING", config_path=config_path)
        cfg["last_status"] = "Deferred (waiting for active Manual run to finish)"
        cfg["next_run_at"] = (now + timedelta(seconds=30)).isoformat()
        save_schedule_config(cfg, config_path=config_path)
        return False

    start_msg = f"Executing scheduled auto-triage run ({cfg['interval_label']})..."
    logger.info(start_msg)
    log_scheduler_event(start_msg, level="INFO", config_path=config_path)
    os.makedirs(os.path.dirname(LAST_RUN_LOG_PATH), exist_ok=True)

    try:
        with open(LAST_RUN_LOG_PATH, 'w', encoding='utf-8') as log_f:
            result = subprocess.run(
                [sys.executable, trigger_script, '--auto'],
                stdout=log_f,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=600,
            )
        finish_now = datetime.now(timezone.utc)
        cfg = load_schedule_config(config_path=config_path)
        cfg["last_run_at"] = finish_now.isoformat()
        cfg["run_count"] = int(cfg.get("run_count", 0)) + 1
        if result.returncode == 0:
            cfg["last_status"] = "SUCCESS"
            done_msg = f"Scheduled auto-triage run #{cfg['run_count']} completed successfully."
            logger.info(done_msg)
            log_scheduler_event(done_msg, level="INFO", config_path=config_path)
        else:
            cfg["last_status"] = f"FAILED (exit code {result.returncode})"
            fail_msg = f"Scheduled auto-triage run #{cfg['run_count']} failed with exit code {result.returncode}."
            logger.warning(fail_msg)
            log_scheduler_event(fail_msg, level="ERROR", config_path=config_path)
        if cfg.get("enabled"):
            cfg["next_run_at"] = compute_next_run_iso(cfg["interval_label"], cfg["interval_seconds"], now=finish_now)
        save_schedule_config(cfg, config_path=config_path)
        return result.returncode == 0
    except Exception as e:
        finish_now = datetime.now(timezone.utc)
        cfg = load_schedule_config(config_path=config_path)
        cfg["last_run_at"] = finish_now.isoformat()
        cfg["last_status"] = f"ERROR: {e}"
        if cfg.get("enabled"):
            cfg["next_run_at"] = compute_next_run_iso(cfg["interval_label"], cfg["interval_seconds"], now=finish_now)
        save_schedule_config(cfg, config_path=config_path)
        err_msg = f"Scheduled auto-triage execution raised exception: {e}"
        logger.error(err_msg)
        log_scheduler_event(err_msg, level="ERROR", config_path=config_path)
        return False


def run_daemon_loop(config_path=SCHEDULE_CONFIG_PATH, pid_path=SCHEDULER_PID_PATH, poll_seconds=5):
    """Background daemon loop that monitors `config/schedule.json` and runs jobs when due."""
    os.makedirs(os.path.dirname(pid_path), exist_ok=True)
    with open(pid_path, 'w', encoding='utf-8') as f:
        f.write(str(os.getpid()))

    logger.info(f"Scheduler daemon started (PID {os.getpid()}). Monitoring {config_path}...")

    running = True

    def handle_sigterm(signum, frame):
        nonlocal running
        logger.info("Scheduler daemon received termination signal. Shutting down...")
        running = False

    signal.signal(signal.SIGTERM, handle_sigterm)
    signal.signal(signal.SIGINT, handle_sigterm)

    try:
        while running:
            cfg = load_schedule_config(config_path=config_path)
            if not cfg.get("enabled"):
                logger.info("Schedule disabled in configuration. Exiting scheduler daemon.")
                break

            if is_schedule_due(cfg):
                execute_scheduled_run(config_path=config_path)

            time.sleep(poll_seconds)
    finally:
        if os.path.exists(pid_path):
            try:
                with open(pid_path, 'r', encoding='utf-8') as f:
                    recorded = int(f.read().strip())
                if recorded == os.getpid():
                    os.remove(pid_path)
            except Exception:
                pass
        logger.info("Scheduler daemon stopped.")


def main():
    parser = argparse.ArgumentParser(description="SWDevFactory Automated Job Scheduler")
    parser.add_argument("--daemon", action="store_true", help="Run continuous background polling loop.")
    parser.add_argument("--once", action="store_true", help="Check schedule once and execute if due (or force run).")
    parser.add_argument("--force", action="store_true", help="With --once, execute immediately regardless of next_run_at.")
    parser.add_argument("--set-interval", type=str, help="Configure schedule interval and enable scheduler.")
    parser.add_argument("--disable", action="store_true", help="Disable the active schedule.")
    parser.add_argument("--status", action="store_true", help="Print current schedule status JSON.")
    parser.add_argument("--config", type=str, default=SCHEDULE_CONFIG_PATH, help="Path to schedule.json.")

    args = parser.parse_args()

    if args.set_interval:
        cfg = configure_schedule(args.set_interval, enabled=True, config_path=args.config)
        print(json.dumps(cfg, indent=2))
        return

    if args.disable:
        cfg = load_schedule_config(config_path=args.config)
        cfg["enabled"] = False
        cfg["next_run_at"] = None
        cfg["updated_at"] = datetime.now(timezone.utc).isoformat()
        save_schedule_config(cfg, config_path=args.config)
        stop_scheduler_daemon()
        print(json.dumps(cfg, indent=2))
        return

    if args.status:
        cfg = load_schedule_config(config_path=args.config)
        cfg["daemon_pid"] = get_daemon_pid()
        print(json.dumps(cfg, indent=2))
        return

    if args.once:
        cfg = load_schedule_config(config_path=args.config)
        if args.force or is_schedule_due(cfg):
            ok = execute_scheduled_run(config_path=args.config)
            sys.exit(0 if ok else 1)
        else:
            logger.info(f"Schedule not yet due (next_run_at={cfg.get('next_run_at')}).")
            sys.exit(0)

    if args.daemon:
        run_daemon_loop(config_path=args.config)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
