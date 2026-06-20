"""
Production Data Service — Schema Mapper
Maps raw production data fields into a standardized Studio-friendly structure.
"""

from .types import ProductionRunSummary, ProductionRunDetail, ProductionTaskResult


# Standardized output fields that Studio consumers can depend on
STUDIO_RUN_FIELDS = [
    "run_id", "mode", "batch_size", "status", "success_count",
    "failed_count", "success_rate", "started_at", "completed_at",
    "duration", "output_paths", "task_results", "search_summary",
    "source_summary", "quality_summary", "ai_smell_summary",
    "self_check_summary", "errors", "warnings",
]


def to_studio_run_list(summary: ProductionRunSummary) -> dict:
    """
    Convert a ProductionRunSummary to a Studio-safe dict.
    Frontend code should call this, never raw internal fields.
    """
    return {
        "run_id": summary.run_id or "",
        "mode": summary.mode or "",
        "batch_size": summary.batch_size or 0,
        "status": summary.status or "",
        "success_count": summary.success_count or 0,
        "failed_count": summary.failed_count or 0,
        "success_rate": summary.success_rate or 0.0,
        "started_at": summary.started_at or "",
        "completed_at": summary.completed_at or "",
        "duration": summary.duration,
        "report_path": summary.report_path or "",
        "json_path": summary.json_path or "",
        "has_real_data": True,
    }


def to_studio_run_detail(detail: ProductionRunDetail) -> dict:
    """
    Convert a ProductionRunDetail to a Studio-safe nested dict.
    """
    return {
        "run_id": detail.run_id or "",
        "mode": detail.mode or "",
        "batch_size": detail.batch_size or 0,
        "status": detail.status or "",
        "success_count": detail.success_count or 0,
        "failed_count": detail.failed_count or 0,
        "success_rate": detail.success_rate or 0.0,
        "started_at": detail.started_at or "",
        "completed_at": detail.completed_at or "",
        "duration": detail.duration,
        "output_paths": detail.output_paths or [],
        "task_results": [_to_studio_task(t) for t in (detail.task_results or [])],
        "search_summary": detail.search_summary or {},
        "source_summary": detail.source_summary or {},
        "quality_summary": detail.quality_summary or {},
        "ai_smell_summary": detail.ai_smell_summary or {},
        "self_check_summary": detail.self_check_summary or {},
        "errors": detail.errors or [],
        "warnings": detail.warnings or [],
        "raw_paths": detail.raw_paths or {},
    }


def _to_studio_task(task: ProductionTaskResult) -> dict:
    """Convert a single task result to Studio-safe dict."""
    return {
        "task_id": task.task_id or "",
        "category": task.category or "",
        "title": task.title or "",
        "status": task.status or "",
        "task_data": task.task_data or {},
        "attachments": task.attachments or [],
        "quality_result": task.quality_result or {},
        "ai_smell_result": task.ai_smell_result or {},
        "self_check_result": task.self_check_result or {},
        "output_files": task.output_files or [],
        "errors": task.errors or [],
        "warnings": task.warnings or [],
    }
