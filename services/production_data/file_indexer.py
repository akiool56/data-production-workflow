"""
Production Data Service — File Indexer
Scans data/outputs/, data/search_logs/, data/source_pool/ and
attempts to associate files with production runs.
"""

import os
from typing import List
from .types import ProductionRunDetail


def _get_project_root() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(here))


def index_outputs(run_id: str, timestamp_prefix: str = "") -> List[str]:
    """
    Scan data/outputs/ for files associated with a given run_id or timestamp.
    Returns list of file paths, or empty list if nothing found.
    """
    root = _get_project_root()
    output_dir = os.path.join(root, "data", "outputs")
    if not os.path.isdir(output_dir):
        return []

    matched: List[str] = []
    # Try matching by run_id in filename
    for f in sorted(os.listdir(output_dir)):
        if run_id.replace(".json", "") in f or run_id in f:
            matched.append(os.path.join(output_dir, f))
        elif timestamp_prefix and timestamp_prefix in f:
            matched.append(os.path.join(output_dir, f))

    # If no match, return some recent files as candidates
    if not matched and timestamp_prefix == "":
        all_files = sorted(os.listdir(output_dir))[-10:]
        matched = [os.path.join(output_dir, f) for f in all_files]

    return matched


def index_search_logs(run_id: str, timestamp_prefix: str = "") -> List[str]:
    """
    Scan data/search_logs/ for files associated with a run.
    """
    root = _get_project_root()
    search_dir = os.path.join(root, "data", "search_logs")
    if not os.path.isdir(search_dir):
        return []

    matched: List[str] = []
    for f in sorted(os.listdir(search_dir)):
        if run_id.replace(".json", "") in f or run_id in f:
            matched.append(os.path.join(search_dir, f))
        elif timestamp_prefix and timestamp_prefix in f:
            matched.append(os.path.join(search_dir, f))

    return matched


def index_source_pool(run_id: str, category: str = "") -> List[str]:
    """
    Scan data/source_pool/ for files associated with a run or category.
    """
    root = _get_project_root()
    pool_dir = os.path.join(root, "data", "source_pool")
    if not os.path.isdir(pool_dir):
        return []

    matched: List[str] = []
    for f in sorted(os.listdir(pool_dir)):
        if run_id.replace(".json", "") in f or run_id in f:
            matched.append(os.path.join(pool_dir, f))
        elif category and category in f:
            matched.append(os.path.join(pool_dir, f))

    return matched


def enrich_detail(detail: ProductionRunDetail) -> ProductionRunDetail:
    """
    Try to associate output files, search logs, and source pool files
    with a production run detail. This is best-effort; missing files
    are simply omitted, not reported as errors.
    """
    ts = detail.started_at[:10] if detail.started_at and len(detail.started_at) >= 10 else ""

    # Associate output files
    output_files = index_outputs(detail.run_id, ts)
    if output_files:
        detail.output_paths.extend(output_files)

    # Associate search logs
    search_files = index_search_logs(detail.run_id, ts)
    if search_files and detail.search_summary is None:
        # Try to read first search log for summary
        try:
            with open(search_files[0], "r", encoding="utf-8") as f:
                detail.search_summary = {"files": search_files, "preview": f.read()[:500]}
        except Exception:
            detail.search_summary = {"files": search_files, "note": "unreadable"}
    elif search_files:
        if isinstance(detail.search_summary, dict):
            detail.search_summary["files"] = search_files

    return detail
