"""
workflow_loader — 从 packages/data-production-workflow/ 加载流水线模块

职责:
1. 管理 Python import path (sys.path)
2. 加载核心流水线模块
3. 提供懒加载和缓存
4. 处理版本兼容
"""
import os
import sys
import importlib
from typing import Optional

# packages/data-production-workflow/ 的绝对路径
PACKAGE_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "packages", "data-production-workflow"
)

_loaded = False
_cache = {}


def ensure_import_path():
    """确保 packages/data-production-workflow/ 在 sys.path 中"""
    global _loaded
    if not _loaded:
        if PACKAGE_ROOT not in sys.path:
            sys.path.insert(0, PACKAGE_ROOT)
        _loaded = True


def load_module(name: str):
    """懒加载一个流水线模块"""
    ensure_import_path()
    if name not in _cache:
        _cache[name] = importlib.import_module(name)
    return _cache[name]


def load_config():
    """加载 config.py（含路径和API配置）"""
    ensure_import_path()
    return load_module("config")


def load_llm_client():
    """加载 LLM 客户端"""
    ensure_import_path()
    return load_module("llm_client")


def load_pipeline():
    """加载 pipeline.py 的主循环"""
    ensure_import_path()
    return load_module("pipeline")


def load_attachment_generator():
    """加载附件搜索/下载模块"""
    ensure_import_path()
    return load_module("attachment_generator")


def load_topic_generator():
    """加载场景设计模块"""
    ensure_import_path()
    return load_module("topic_generator")


def load_question_generator():
    """加载题目生成模块"""
    ensure_import_path()
    return load_module("question_generator")


def load_output_formatter():
    """加载输出格式化模块"""
    ensure_import_path()
    return load_module("output_formatter")


def get_workflow_router():
    """加载工作流路由"""
    ensure_import_path()
    return load_module("backend.workflows.workflow_router")


def load_l2_workflow():
    """加载L2工作流（可能失败）"""
    try:
        ensure_import_path()
        return load_module("backend.workflows.l2_workflow")
    except Exception:
        return None


def load_ai_smell_detector():
    """加载AI感检测"""
    ensure_import_path()
    return load_module("backend.guards.ai_smell_detector")


def load_quality_checker():
    """加载质量检测"""
    ensure_import_path()
    return load_module("backend.guards.topic_quality_checker")


def get_package_info() -> dict:
    """返回包信息"""
    return {
        "package_root": PACKAGE_ROOT,
        "in_sys_path": PACKAGE_ROOT in sys.path,
        "modules_loaded": list(_cache.keys()),
    }
