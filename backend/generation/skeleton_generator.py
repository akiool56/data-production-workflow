"""
v3.3 题目骨架生成器 — 先生成骨架再写题面，不允许直接写题
"""
import random
import os
from datetime import datetime
from typing import Dict, List, Optional


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def generate_skeleton(
    uid: str,
    category_path: Dict[str, str],
    attachments: List[Dict],
    topic_hint: Dict,
    batch_history: List[Dict] = None,
) -> Dict:
    """
    生成题目骨架，包含所有必要字段。
    不直接写题面——骨架先通过质检再写题。
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    style_config = load_yaml_config(os.path.join(BASE, "config", "topic_style_rules.yaml"))

    if batch_history is None:
        batch_history = []

    # 风格变量
    style_engine = style_config.get("style_engine", {})
    opening_modes = style_engine.get("opening_modes", ["直接说事"])
    tones = style_engine.get("tones", ["务实简短"])
    ending_modes = style_engine.get("ending_modes", ["产物自然带出"])
    rhythms = style_engine.get("sentence_rhythm", ["数字开场，问题收束"])

    # 避免与历史重复
    used_openings = [p.get("_opening_mode", "") for p in batch_history]
    available_openings = [o for o in opening_modes if o not in used_openings[-3:]]
    if not available_openings:
        available_openings = opening_modes
    opening = random.choice(available_openings)

    tone = random.choice(tones)
    ending = random.choice(ending_modes)
    rhythm = random.choice(rhythms)

    # 提取附件信息
    attachment_names = [a.get("文件名", "") for a in attachments if a.get("下载状态") == "成功"]
    has_attachments = len(attachment_names) > 0

    # 领域信息
    cat1 = category_path.get("一级目录", "")
    cat2 = category_path.get("二级目录", cat1)
    cat3 = category_path.get("三级目录", cat1)

    # 场景信息
    decision = topic_hint.get("核心决策问题", "")
    role = topic_hint.get("核心角色", "")
    scenario = topic_hint.get("场景描述", "")

    # 从场景中提取数字
    import re
    numbers = re.findall(r'\d+[\.\d]*\s*[万亿千百%个元年倍]?', scenario)
    specific_numbers = numbers[:5] if numbers else []

    skeleton = {
        "uid": uid,
        "domain_level_1": cat1,
        "domain_level_2": cat2,
        "domain_level_3": cat3,
        "task_type_internal": "L1探索型",
        "opening_mode": opening,
        "tone": tone,
        "ending_mode": ending,
        "sentence_rhythm": rhythm,
        "subject": topic_hint.get("场景摘要", ""),
        "role": role,
        "business_context": scenario[:200],
        "trigger_event": decision,
        "specific_numbers": specific_numbers,
        "internal_constraints": _extract_constraints(scenario, cat1),
        "external_sources": attachment_names,
        "attachments_used": attachment_names,
        "core_conflict": decision,
        "single_core_task": decision,
        "output_format": _select_output_format(uid, cat1, scenario),
        "expected_output": topic_hint.get("场景摘要", ""),
        "risk_if_wrong": "决策错误可能导致资源浪费或合规风险",
        "avoid_similarity_with": [p.get("uid", "") for p in batch_history[-3:]],
        "_has_attachments": has_attachments,
        "_generated_at": datetime.now().isoformat(),
    }

    return skeleton


def _extract_constraints(scenario: str, category: str) -> List[str]:
    """从场景描述中提取约束条件"""
    constraints = []
    import re
    budget_match = re.search(r'(\d+)\s*(万元|亿元|元)', scenario)
    if budget_match:
        constraints.append(f"预算上限: {budget_match.group(0)}")
    time_match = re.search(r'(\d+)\s*(天|周|月|年内)', scenario)
    if time_match:
        constraints.append(f"时间期限: {time_match.group(0)}")
    return constraints[:5]


def _select_output_format(uid: str, category: str, scenario: str) -> str:
    """根据任务性质选择产物格式，UID尾数只做轻微扰动"""
    # 投资/测算类 → XLSX
    if any(kw in scenario for kw in ["投资", "估值", "测算", "成本", "预算", "现金流", "回报"]):
        return "XLSX/Excel"
    # 原型/看板类 → HTML
    if any(kw in scenario for kw in ["原型", "demo", "Demo", "看板", "页面", "前端"]):
        return "HTML"
    # 汇报/路演类 → PPTX
    if any(kw in scenario for kw in ["汇报", "路演", "投委会", "演示", "PPT"]):
        return "PPTX/PPTX演示文稿"
    # 结构化数据 → JSON
    if any(kw in scenario for kw in ["规则", "清单", "数据文件", "指标表"]):
        return "JSON/JSON数据文件"
    # 默认 → DOCX 或 Markdown
    formats = ["DOCX/Word", "DOCX/Word", "Markdown/Markdown简报"]  # DOCX 权重更高
    return random.choice(formats)
