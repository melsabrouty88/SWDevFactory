#!/usr/bin/env python3
"""
System Log & Execution Summary Parser for SWDevFactory Dashboard (G4).

Parses `logs/last_run.log`, `logs/scheduler.log`, and `logs/github_sync_errors.log`
to extract structured `Execution Summary` metrics, error/warning counts, and
filtered diagnostic streams for the Streamlit UI.
"""

import os
import re

SUMMARY_KEYS = {
    "Status": "status",
    "Trigger Mode": "trigger_mode",
    "Processed Ticket": "processed_ticket",
    "Feature Branch": "feature_branch",
    "Pull Request": "pull_request",
    "Errors": "errors",
    "Warnings": "warnings",
    "Next Steps": "next_steps",
}


def parse_execution_summary(log_text: str) -> dict:
    """
    Extracts key-value fields from the `Execution Summary:` block in `logs/last_run.log`.

    Returns:
        dict with keys:
          has_summary (bool), status, trigger_mode, processed_ticket,
          feature_branch, pull_request, errors, warnings, next_steps
    """
    result = {
        "has_summary": False,
        "status": "N/A",
        "trigger_mode": "N/A",
        "processed_ticket": "N/A",
        "feature_branch": "N/A",
        "pull_request": "N/A",
        "errors": "None",
        "warnings": "None",
        "next_steps": "N/A",
    }
    if not log_text or "Execution Summary:" not in log_text:
        return result

    # Parse the last occurrence of Execution Summary in the log
    summary_section = log_text.split("Execution Summary:")[-1]
    if "--- END AGENT LOG STREAM ---" in summary_section:
        summary_section = summary_section.split("--- END AGENT LOG STREAM ---")[0]

    for raw_line in summary_section.splitlines():
        line = raw_line.strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if key in SUMMARY_KEYS:
            result[SUMMARY_KEYS[key]] = val
            result["has_summary"] = True

    return result


def is_error_line(line: str) -> bool:
    """Returns True if a log line represents an error."""
    stripped = line.strip()
    if not stripped:
        return False
    if "[ERROR]" in stripped or stripped.startswith("Traceback") or stripped.startswith("ERROR:"):
        return True
    if stripped.startswith("Errors:") and stripped.split(":", 1)[1].strip().lower() not in ("none", ""):
        return True
    return False


def is_warning_line(line: str) -> bool:
    """Returns True if a log line represents a warning or fallback event."""
    stripped = line.strip()
    if not stripped or is_error_line(stripped):
        return False
    if "[WARN]" in stripped or "[WARNING]" in stripped:
        return True
    if stripped.startswith("Warnings:") and stripped.split(":", 1)[1].strip().lower() not in ("none", ""):
        return True
    return False


def analyze_log_content(log_text: str) -> dict:
    """
    Analyzes raw log text and returns structured line counts, extracted error/warning lines,
    and parsed Execution Summary metadata.
    """
    if not log_text:
        return {
            "total_lines": 0,
            "error_lines": [],
            "warning_lines": [],
            "info_lines": [],
            "error_count": 0,
            "warning_count": 0,
            "summary": parse_execution_summary(""),
        }

    lines = [line for line in log_text.splitlines() if line.strip()]
    error_lines = [line.strip() for line in lines if is_error_line(line)]
    warning_lines = [line.strip() for line in lines if is_warning_line(line)]
    info_lines = [line.strip() for line in lines if "[INFO]" in line]

    return {
        "total_lines": len(lines),
        "error_lines": error_lines,
        "warning_lines": warning_lines,
        "info_lines": info_lines,
        "error_count": len(error_lines),
        "warning_count": len(warning_lines),
        "summary": parse_execution_summary(log_text),
    }


def filter_log_lines(log_text: str, filter_mode: str = "All Lines") -> str:
    """
    Filters raw log content according to the selected UI filter mode:
    - "All Lines"
    - "Errors & Warnings Only"
    - "Errors Only"
    """
    if not log_text or filter_mode == "All Lines":
        return log_text or ""

    lines = log_text.splitlines()
    if filter_mode == "Errors Only":
        filtered = [line for line in lines if is_error_line(line)]
    elif filter_mode == "Errors & Warnings Only":
        filtered = [line for line in lines if is_error_line(line) or is_warning_line(line)]
    else:
        filtered = lines

    return "\n".join(filtered)


def read_log_file(path: str) -> str:
    """Safely reads a UTF-8 log file from disk, returning empty string if missing."""
    if not path or not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def build_token_analytics_chart_option(grouped_records: list) -> dict:
    """
    Builds an Apache ECharts bar chart option visualizing estimated USD cost
    and prompt/completion token estimates per subagent (G13).
    """
    names = []
    costs = []
    prompt_tokens = []
    completion_tokens = []

    for rec in grouped_records or []:
        names.append(str(rec.get("subagent_name", "Unknown")))
        costs.append(round(float(rec.get("estimated_cost", 0.0) or 0.0), 6))
        prompt_tokens.append(int(rec.get("prompt_tokens", 0) or 0))
        completion_tokens.append(int(rec.get("completion_tokens", 0) or 0))

    return {
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "legend": {"data": ["Estimated Cost (USD)"]},
        "grid": {"left": "4%", "right": "4%", "bottom": "12%", "containLabel": True},
        "xAxis": {"type": "category", "data": names, "axisLabel": {"interval": 0}},
        "yAxis": {"type": "value", "name": "Est. Cost ($)"},
        "series": [
            {
                "name": "Estimated Cost (USD)",
                "type": "bar",
                "data": [
                    {
                        "value": c,
                        "promptTokens": p,
                        "completionTokens": comp,
                    }
                    for c, p, comp in zip(costs, prompt_tokens, completion_tokens)
                ],
                "itemStyle": {"color": "#3B82F6", "borderRadius": [4, 4, 0, 0]},
            }
        ],
    }
