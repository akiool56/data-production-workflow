"""
Production Data Service — Run Loader
Scans data/batch_logs/ for production_run_*.json, returns structured summaries.
"""

import json
import os
import glob
from typing import List, Optional
from .types import ProductionRunSummary, ProductionRunDetail, ProductionTaskResult


def _get_data_dir() -> str:
    """Get the project data directory relative to this file."""
    here = os.path.dirname(os.path.abspath(__file__))
    # Go up from services/production_data/ to project root
    project_root = os.path.dirname(os.path.dirname(here))
    data_dir = os.path.join(project_root, "data", "batch_logs")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def list_runs(limit: int = 50) -> List[ProductionRunSummary]:
    """
    Scan data/batch_logs/ for production_run_*.json files.
    Returns runs sorted by timestamp descending (most recent first).
    """
    data_dir = _get_data_dir()
    pattern = os.path.join(data_dir, "production_run_*.json")
    files = glob.glob(pattern)

    runs: List[ProductionRunSummary] = []
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)

            summary = _extract_summary(data, f)
            runs.append(summary)
        except (json.JSONDecodeError, KeyError, Exception) as e:
            # Return structured error by including a minimal entry
            runs.append(ProductionRunSummary(
                run_id=os.path.basename(f).replace(".json", ""),
                mode="unknown",
                batch_size=0,
                status=f"parse_error: {str(e)[:60]}",
                success_count=0,
                failed_count=0,
                success_rate=0.0,
                started_at="",
                json_path=f,
            ))

    # Sort by started_at descending (most recent first)
    runs.sort(key=lambda r: r.started_at or "", reverse=True)
    return runs[:limit]


def get_run(run_id_or_path: str) -> Optional[ProductionRunDetail]:
    """
    Get a single production run by ID (filename stem) or full path.
    Returns None if not found or parse error.
    """
    data_dir = _get_data_dir()

    # Try as full path first
    if os.path.isfile(run_id_or_path):
        path = run_id_or_path
    else:
        # Try as filename stem
        path = os.path.join(data_dir, f"{run_id_or_path}.json")
        if not os.path.isfile(path):
            # Try without .json suffix
            path = os.path.join(data_dir, run_id_or_path)
            if not os.path.isfile(path):
                return None

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return _extract_detail(data, path)
    except (json.JSONDecodeError, Exception):
        return None


def _extract_summary(data: dict, file_path: str) -> ProductionRunSummary:
    """Extract summary-level fields from a production run JSON."""
    mode = data.get("mode", data.get("production_mode", ""))
    batch_size = data.get("batch_size", data.get("n", 0))
    if isinstance(batch_size, str):
        try:
            batch_size = int(batch_size)
        except ValueError:
            batch_size = 0

    started_at = data.get("started_at", data.get("timestamp", data.get("created_at", "")))
    completed_at = data.get("completed_at", data.get("finished_at", ""))

    # Calculate success/failed from task_results if present
    task_results = data.get("task_results", data.get("tasks", data.get("results", [])))
    success_count = 0
    failed_count = 0
    if isinstance(task_results, list):
        for t in task_results:
            s = t.get("status", t.get("result", "")).lower()
            if s in ("success", "completed", "passed"):
                success_count += 1
            elif s in ("failed", "error"):
                failed_count += 1
    else:
        # Fallback to top-level counts
        success_count = data.get("success_count", data.get("completed_count", 0))
        failed_count = data.get("failed_count", data.get("error_count", 0))

    total = success_count + failed_count or 1
    success_rate = round(success_count / total * 100, 1)

    status = data.get("status", "completed" if failed_count == 0 else "partial")
    duration = data.get("duration", data.get("duration_seconds", None))
    if duration is None and started_at and completed_at:
        try:
            from datetime import datetime
            s = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
            e = datetime.fromisoformat(completed_at.replace("Z", "+00:00"))
            duration = (e - s).total_seconds()
        except Exception:
            pass
    if duration is not None:
        duration = round(float(duration), 1)

    json_path = file_path
    report_path = file_path.replace(".json", ".md") if file_path.endswith(".json") else None
    if report_path and not os.path.isfile(report_path):
        report_path = None

    run_id = data.get("run_id", data.get("batch_id", os.path.basename(file_path).replace(".json", "")))

    return ProductionRunSummary(
        run_id=str(run_id),
        mode=str(mode),
        batch_size=batch_size,
        status=str(status),
        success_count=success_count,
        failed_count=failed_count,
        success_rate=success_rate,
        started_at=str(started_at),
        completed_at=str(completed_at) if completed_at else None,
        duration=duration,
        report_path=report_path,
        json_path=json_path,
    )


def _extract_detail(data: dict, file_path: str) -> ProductionRunDetail:
    """Extract full detail from a production run JSON."""
    summary = _extract_summary(data, file_path)
    detail = ProductionRunDetail(
        run_id=summary.run_id,
        mode=summary.mode,
        batch_size=summary.batch_size,
        status=summary.status,
        success_count=summary.success_count,
        failed_count=summary.failed_count,
        success_rate=summary.success_rate,
        started_at=summary.started_at,
        completed_at=summary.completed_at,
        duration=summary.duration,
        raw_paths={
            "json": file_path,
            "md": file_path.replace(".json", ".md") if file_path.endswith(".json") else None,
        },
    )

    # Extract output paths
    detail.output_paths = data.get("output_paths", data.get("output_files", []))

    # Extract task_results
    raw_tasks = data.get("task_results", data.get("tasks", data.get("results", [])))
    if isinstance(raw_tasks, list):
        for t in raw_tasks:
            task = ProductionTaskResult(
                task_id=str(t.get("task_id", t.get("uid", t.get("id", "")))),
                category=str(t.get("category", t.get("行业类目", t.get("industry", "")))),
                title=str(t.get("title", t.get("题目", t.get("topic", "")))),
                status=str(t.get("status", t.get("result", ""))),
            )
            task.task_data = t
            task.attachments = _extract_attachments(t)
            task.quality_result = t.get("quality_result", t.get("质检结果", t.get("quality_check", None)))
            task.ai_smell_result = t.get("ai_smell_result", t.get("AI感检测", None))
            task.self_check_result = t.get("self_check_result", t.get("自检结果", t.get("self_check", None)))
            task.output_files = t.get("output_files", t.get("output_paths", []))
            task.errors = t.get("errors", t.get("error_messages", []))
            task.warnings = t.get("warnings", t.get("warning_messages", []))

            if isinstance(task.errors, str):
                task.errors = [task.errors]
            if isinstance(task.warnings, str):
                task.warnings = [task.warnings]

            detail.task_results.append(task)

    # Extract summaries
    detail.search_summary = data.get("search_summary", data.get("搜索摘要", None))
    detail.source_summary = data.get("source_summary", data.get("附件摘要", data.get("source_pool_summary", None)))
    detail.quality_summary = data.get("quality_summary", data.get("质检摘要", data.get("quality_report", None)))
    detail.ai_smell_summary = data.get("ai_smell_summary", data.get("AI感摘要", data.get("ai_smell_report", None)))
    detail.self_check_summary = data.get("self_check_summary", data.get("自检摘要", data.get("self_check_report", None)))

    detail.errors = data.get("errors", data.get("global_errors", []))
    detail.warnings = data.get("warnings", data.get("global_warnings", []))
    if isinstance(detail.errors, str):
        detail.errors = [detail.errors]
    if isinstance(detail.warnings, str):
        detail.warnings = [detail.warnings]

    # Collect all output paths
    paths = []
    if report_path := detail.raw_paths.get("md"):
        if os.path.isfile(report_path):
            paths.append(report_path)
    paths.extend(detail.output_paths)
    detail.output_paths = paths

    return detail


def _extract_attachments(task: dict) -> list[dict]:
    """Extract attachment info from a task dict."""
    attachments = task.get("attachments", task.get("附件列表", []))
    if isinstance(attachments, list):
        result = []
        for a in attachments:
            if isinstance(a, str):
                result.append({"name": a, "url": "", "file_type": ""})
            elif isinstance(a, dict):
                result.append({
                    "name": a.get("name", a.get("文件名", "")),
                    "url": a.get("url", a.get("链接", a.get("source_url", ""))),
                    "file_type": a.get("file_type", a.get("格式", a.get("type", ""))),
                    "size": a.get("size", a.get("文件大小", None)),
                    "source": a.get("source", a.get("来源", "")),
                })
        return result
    return []
