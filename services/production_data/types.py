"""
Production Data Service — Type Definitions
Maps real production run data to structured Studio-readable summaries.
"""

from typing import Any, Optional


class ProductionTaskResult:
    """Single task result within a production run."""
    def __init__(self, **kwargs):
        self.task_id = ""
        self.category = ""
        self.title = ""
        self.status = "unknown"
        self.task_data: Optional[dict] = None
        self.attachments: list[dict] = []
        self.quality_result: Optional[dict] = None
        self.ai_smell_result: Optional[dict] = None
        self.self_check_result: Optional[dict] = None
        self.output_files: list[str] = []
        self.errors: list[str] = []
        self.warnings: list[str] = []
        for k, v in kwargs.items():
            setattr(self, k, v)


class ProductionAttachment:
    """Attachment metadata extracted from a production task."""
    def __init__(self, **kwargs):
        self.name = ""
        self.url = ""
        self.file_type = ""
        self.size: Optional[int] = None
        self.source: Optional[str] = None
        for k, v in kwargs.items():
            setattr(self, k, v)


class ProductionError:
    """A structured error entry."""
    def __init__(self, **kwargs):
        self.code = ""
        self.message = ""
        self.source: Optional[str] = None
        for k, v in kwargs.items():
            setattr(self, k, v)


class ProductionRunSummary:
    """Summary of a single production run (list-level)."""
    def __init__(self, **kwargs):
        self.run_id = ""
        self.mode = ""
        self.batch_size = 0
        self.status = ""
        self.success_count = 0
        self.failed_count = 0
        self.success_rate = 0.0
        self.started_at = ""
        self.completed_at: Optional[str] = None
        self.duration: Optional[float] = None
        self.report_path: Optional[str] = None
        self.json_path: Optional[str] = None
        self.has_real_data = True
        for k, v in kwargs.items():
            setattr(self, k, v)

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "batch_size": self.batch_size,
            "status": self.status,
            "success_count": self.success_count,
            "failed_count": self.failed_count,
            "success_rate": self.success_rate,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration": self.duration,
            "report_path": self.report_path,
            "json_path": self.json_path,
            "has_real_data": self.has_real_data,
        }


class ProductionRunDetail:
    """Full detail of a production run."""
    def __init__(self, **kwargs):
        self.run_id = ""
        self.mode = ""
        self.batch_size = 0
        self.status = ""
        self.success_count = 0
        self.failed_count = 0
        self.success_rate = 0.0
        self.started_at = ""
        self.completed_at: Optional[str] = None
        self.duration: Optional[float] = None
        self.output_paths: list[str] = []
        self.task_results: list[ProductionTaskResult] = []
        self.search_summary: Optional[dict] = None
        self.source_summary: Optional[dict] = None
        self.quality_summary: Optional[dict] = None
        self.ai_smell_summary: Optional[dict] = None
        self.self_check_summary: Optional[dict] = None
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.raw_paths: dict = {}
        for k, v in kwargs.items():
            setattr(self, k, v)

    def to_summary(self) -> "ProductionRunSummary":
        return ProductionRunSummary(
            run_id=self.run_id,
            mode=self.mode,
            batch_size=self.batch_size,
            status=self.status,
            success_count=self.success_count,
            failed_count=self.failed_count,
            success_rate=self.success_rate,
            started_at=self.started_at,
            completed_at=self.completed_at,
            duration=self.duration,
        )
