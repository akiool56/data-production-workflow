"""
v3.3 同批次多样性检测器 — 开头重复、风格重复、任务结构重复
"""
import os
from typing import List, Dict, Tuple


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def check_batch_diversity(
    current_topic: str,
    batch_topics: List[Dict],
    opening_mode: str = "",
    tone: str = "",
    skeleton: dict = None,
) -> Tuple[bool, List[str]]:
    """
    检测当前题目与同批次其他题目是否有重复。
    返回 (is_diverse, issues)
    """
    issues = []

    if not batch_topics:
        return True, []

    current_start = current_topic[:10] if len(current_topic) >= 10 else current_topic

    for prev in batch_topics:
        prev_text = prev.get("题目", "")
        prev_start = prev_text[:10] if len(prev_text) >= 10 else prev_text

        # 开头10字检测
        if current_start == prev_start:
            issues.append(f"[DUP] 开头10字与 {prev.get('uid', '?')} 完全雷同: '{current_start}'")

        # 核心任务检测
        prev_task = prev.get("任务概括", "")
        curr_task = skeleton.get("single_core_task", "") if skeleton else ""
        if prev_task and curr_task and _task_similarity(prev_task, curr_task) > 0.85:
            issues.append(f"[SIMILAR] 核心任务与 {prev.get('uid', '?')} 高度相似")

    # 风格统计
    if opening_mode:
        same_opening = sum(1 for p in batch_topics if p.get("_opening_mode") == opening_mode)
        if same_opening >= len(batch_topics) * 0.25:
            issues.append(f"[STYLE] 开头模式'{opening_mode}'在批次中重复过高")

    if tone:
        same_tone = sum(1 for p in batch_topics if p.get("_tone") == tone)
        if same_tone >= len(batch_topics) * 0.35:
            issues.append(f"[STYLE] 语气'{tone}'在批次中重复过高")

    return len([i for i in issues if i.startswith("[DUP]")]) == 0, issues


def check_historical_similarity(
    current_topic: str,
    history_topics: List[Dict],
    threshold: float = 0.86,
) -> Tuple[bool, List[str]]:
    """
    检测当前题目与历史题库的相似度。
    使用简单的字符级Jaccard相似度作为快速筛选。
    """
    issues = []

    if not history_topics:
        return True, []

    curr_chars = set(current_topic)

    for prev in history_topics[-50:]:  # 只比对最近50道
        prev_text = prev.get("题目", "")
        prev_chars = set(prev_text)

        if not prev_chars:
            continue

        # 快速 Jaccard 相似度
        intersection = len(curr_chars & prev_chars)
        union = len(curr_chars | prev_chars)
        similarity = intersection / max(union, 1)

        if similarity > threshold:
            issues.append(f"[HISTORY] 与历史题目 {prev.get('uid', '?')} 相似度过高 ({similarity:.2f})")

    return len(issues) == 0, issues


def _task_similarity(task_a: str, task_b: str) -> float:
    """简单的任务文本相似度"""
    chars_a = set(task_a)
    chars_b = set(task_b)
    if not chars_a or not chars_b:
        return 0.0
    return len(chars_a & chars_b) / max(len(chars_a | chars_b), 1)
