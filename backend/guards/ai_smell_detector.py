"""
v3.3 AI感检测器 — 检测题目中的AI模板句、硬禁词、模板开头
返回结构化 dict，兼容旧 tuple 格式。
"""
import re
import os
from typing import List, Tuple, Dict, Any, Union


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def detect_ai_smell(topic_text: str) -> Dict[str, Any]:
    """
    检测题目中的AI感。

    参数:
        topic_text: 题目文本内容

    返回:
        {
            "has_ai_smell": bool,        # 是否有AI感
            "issues": List[str],          # 硬禁词+硬模式命中的列表
            "warnings": List[str],        # 软警告命中的列表
            "score": float,               # 违规密度分数 (0-100, 越高越严重)
            "severity": str,              # "pass" | "warning" | "fail"
        }
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    config = load_yaml_config(os.path.join(BASE, "config", "ai_smell_ban_rules.yaml"))

    hard_phrases = config.get("hard_ban_phrases", [])
    hard_patterns = config.get("hard_ban_patterns", [])
    soft_patterns = config.get("soft_warning_patterns", [])

    issues = []
    warnings = []

    # 硬禁词检测
    for phrase in hard_phrases:
        if phrase in topic_text:
            issues.append(f"[HARD] 硬禁词: '{phrase}'")

    # 硬模式检测
    for pattern in hard_patterns:
        if re.search(pattern, topic_text):
            issues.append(f"[HARD] 模板句匹配: {pattern[:40]}...")

    # 软警告检测
    for pattern in soft_patterns:
        if re.search(pattern, topic_text):
            warnings.append(f"[SOFT] 可疑模板表达: {pattern[:40]}...")

    has_ai_smell = len(issues) > 0
    total_len = len(topic_text) or 1
    score = min(100.0, (len(issues) * 20 + len(warnings) * 10))  # 密度估算

    if has_ai_smell:
        severity = "fail"
    elif warnings:
        severity = "warning"
    else:
        severity = "pass"

    return {
        "has_ai_smell": has_ai_smell,
        "issues": issues,
        "warnings": warnings,
        "all_issues": issues + warnings,
        "score": score,
        "severity": severity,
    }


def normalize_ai_smell_result(result: Any) -> Dict[str, Any]:
    """
    兼容适配：将任意输入格式统一为 dict。
    支持旧式 tuple[bool, list]、dict、None 等。

    用法:
        raw = detect_ai_smell(text)
        safe = normalize_ai_smell_result(raw)
        safe["has_ai_smell"]  # 始终可用
    """
    if result is None:
        return {
            "has_ai_smell": False,
            "issues": [],
            "warnings": [],
            "all_issues": [],
            "score": 0.0,
            "severity": "pass",
        }

    if isinstance(result, dict):
        # 已经是 dict，补全缺失字段
        return {
            "has_ai_smell": result.get("has_ai_smell", False),
            "issues": result.get("issues", result.get("all_issues", [])),
            "warnings": result.get("warnings", []),
            "all_issues": result.get("all_issues", result.get("issues", [])),
            "score": result.get("score", 0.0),
            "severity": result.get("severity", "pass"),
        }

    if isinstance(result, (tuple, list)) and len(result) >= 2:
        # 旧式 tuple[bool, list]
        has_smell = bool(result[0])
        all_issues = list(result[1]) if isinstance(result[1], (list, tuple)) else [str(result[1])]
        return {
            "has_ai_smell": has_smell,
            "issues": all_issues,
            "warnings": [],
            "all_issues": all_issues,
            "score": 50.0 if has_smell else 0.0,
            "severity": "fail" if has_smell else "pass",
        }

    # 兜底
    return {
        "has_ai_smell": False,
        "issues": [],
        "warnings": [],
        "all_issues": [],
        "score": 0.0,
        "severity": "pass",
    }
