"""
schema_mapper — 将原工作流内部数据映射为标准化Schema

Studio 和其他消费者只读取此模块标准化后的字段，
不直接依赖内部数据结构。
"""
from datetime import datetime
from typing import Dict, Any, List, Optional


# ---- 标准产出Schema ----

PRODUCTION_RUN_SCHEMA = {
    "version": "1.0",
    "description": "Production Run 标准Schema",
    "fields": {
        "run_id": "str — 运行唯一标识 (YYYYMMDD_HHMMSS_mode_N题)",
        "started_at": "str — ISO 启动时间",
        "completed_at": "str — ISO 完成时间",
        "duration_seconds": "float — 运行耗时",
        "mode": "str — l1 或 l2",
        "batch_name": "str — 批次名称",
        "batch_size": "int — 计划题数",
        "succeeded": "int — 成功题数",
        "failed": "int — 失败题数",
        "success_rate": "float — 成功率 0-100",
        "errors": "list[ErrorSchema] — 错误列表",
        "attachments": "AttachmentStats — 附件统计",
        "quality": "QualityStats — 质量检测统计",
        "outputs": "OutputPaths — 产物路径",
    }
}

ERROR_SCHEMA = {
    "version": "1.0",
    "fields": {
        "stage": "str — 错误发生阶段",
        "error_type": "str — 错误类型",
        "error_message": "str — 错误描述",
        "input_summary": "str — 输入摘要",
        "retry_count": "int — 已重试次数",
        "recoverable": "bool — 是否可恢复",
        "suggested_fix": "str — 修复建议",
    }
}

TASK_DATA_SCHEMA = {
    "version": "1.0",
    "description": "单题数据标准Schema (24字段)",
    "fields": {
        "uid": "str — 题目ID (陈嘉豪_MMDD_NNN)",
        "题目": "str — 题面（自然语言，200-500字）",
        "任务类型": "str — L1探索型 或 L2流程型",
        "题目领域一级目录": "str — 9大一级类目之一",
        "题目领域二级目录": "str — 二级分类",
        "题目领域三级目录": "str — 三级分类",
        "任务概括": "str — 任务摘要",
        "出题人的工作年限": "str — 3-5年 或 5-8年",
        "人类所需完成时间": "str — 预计耗时",
        "相关附件": "str — 附件文件名列表",
        "附件格式标签": "str — 格式标识",
        "附件内容（总结概括）": "str — 附件简介",
        "产物格式标签": "str — 产物格式",
        "产物内容（总结概括）": "str — 产物要求",
        "做题关键步骤": "str — 步骤列表",
        "打分checklist": "str — checklist列表",
        "标注专家姓名": "str — 标注者",
        "内部质检": "str — 质检结果",
        "原因": "str — 原因",
        "质检员": "str — 质检员",
        "是否修改": "str — 修改标记",
        "是否提交": "str — 提交标记",
        "日期": "str — 日期",
        "标注人员": "str — 标注人员",
    }
}


def map_run_data_to_schema(run_data: Dict[str, Any]) -> Dict[str, Any]:
    """将内部 run_data 映射为标准化输出"""
    return {
        "run_id": run_data.get("run_id", ""),
        "started_at": run_data.get("started_at", ""),
        "completed_at": run_data.get("completed_at", ""),
        "duration_seconds": run_data.get("duration", 0),
        "mode": run_data.get("mode", ""),
        "batch_name": run_data.get("batch_name", ""),
        "batch_size": run_data.get("batch_size", 0),
        "succeeded": run_data.get("succeeded", 0),
        "failed": run_data.get("failed", 0),
        "success_rate": run_data.get("success_rate", 0),
        "errors": [
            map_error_to_schema(e) for e in run_data.get("errors", [])
        ],
        "attachments": {
            "target": run_data.get("target_attachments", 0),
            "download_attempts": run_data.get("download_attempts", 0),
            "download_successes": run_data.get("download_successes", 0),
            "download_success_rate": run_data.get("download_success_rate", 0),
            "rejected": run_data.get("rejected_attachments", []),
        },
        "quality": {
            "ai_smell_checked": run_data.get("ai_smell_checked", 0),
            "ai_smell_passed": run_data.get("ai_smell_passed", 0),
            "quality_checked": run_data.get("quality_checked", 0),
            "quality_passed": run_data.get("quality_passed", 0),
            "self_checked": run_data.get("self_checked", 0),
            "self_check_passed": run_data.get("self_check_passed", 0),
            "ai_smell_detail": run_data.get("ai_smell_detail", ""),
        },
        "outputs": {
            "output_dir": run_data.get("output_dir", ""),
            "csv_path": run_data.get("csv_path", ""),
            "json_path": run_data.get("json_path", ""),
            "summary_path": run_data.get("summary_path", ""),
            "search_log_dir": run_data.get("search_log_dir", ""),
            "source_pool_dir": run_data.get("source_pool_dir", ""),
        },
    }


def map_error_to_schema(error: Dict[str, Any]) -> Dict[str, Any]:
    """将内部 error dict 映射为标准 ErrorSchema"""
    return {
        "stage": error.get("stage", ""),
        "error_type": error.get("error_type", ""),
        "error_message": error.get("error_message", ""),
        "input_summary": error.get("input_summary", ""),
        "retry_count": error.get("retry_count", 0),
        "recoverable": error.get("recoverable", True),
        "suggested_fix": error.get("suggested_fix", ""),
    }


def map_task_data_to_schema(task: Dict[str, Any]) -> Dict[str, Any]:
    """将内部单题数据映射为标准24字段输出"""
    schema = {}
    for field in TASK_DATA_SCHEMA["fields"]:
        schema[field] = task.get(field, "")
    return schema


def get_search_log_schema() -> Dict:
    """搜索日志Schema定义"""
    return {
        "run_id": "str",
        "mode": "str",
        "batch_name": "str",
        "executed_at": "str (ISO datetime)",
        "total_queries": "int",
        "target_attachments": "int",
        "download_attempts": "int",
        "download_successes": "int",
        "queries": "list[str] (可选)",
        "sources_tried": "list[str] (可选)",
    }
