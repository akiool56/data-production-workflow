"""
v3.3 L2骨架生成器 — 流程型题目骨架，含24个必填字段
"""
import os
import random
from datetime import datetime
from typing import Dict, List, Optional


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def generate_l2_skeleton(
    uid: str,
    category_path: Dict[str, str],
    attachments: List[Dict],
    archetype: str = None,
    batch_history: List[Dict] = None,
) -> Dict:
    """生成L2流程型题目骨架"""
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    if batch_history is None:
        batch_history = []

    # 加载配置
    topic_config = load_yaml_config(os.path.join(BASE, "config", "l2_topic_rules.yaml"))
    archetypes_config = load_yaml_config(os.path.join(BASE, "config", "l2_task_archetypes.yaml"))
    style_config = load_yaml_config(os.path.join(BASE, "config", "l2_style_rules.yaml"))
    product_config = load_yaml_config(os.path.join(BASE, "config", "l2_product_rules.yaml"))

    # 选择archetype
    all_archetypes = archetypes_config.get("archetypes", {})
    if archetype and archetype in all_archetypes:
        selected_archetype = all_archetypes[archetype]
    elif all_archetypes:
        selected_archetype = random.choice(list(all_archetypes.values()))
    else:
        selected_archetype = {"flow": [], "typical_attachments": []}

    # 附件角色分配
    attachment_names = [a.get("文件名", "") for a in attachments if a.get("下载状态") == "成功"]
    has_attachments = len(attachment_names) >= 4

    # 为附件分配角色
    role_labels = ["policy_or_rule", "data_table", "case_or_benchmark",
                   "internal_material", "evidence_source", "output_template"]
    attachment_roles = {}
    for i, name in enumerate(attachment_names):
        if i < len(role_labels):
            attachment_roles[name] = role_labels[i]

    # 领域信息
    cat1 = category_path.get("一级目录", "")
    cat2 = category_path.get("二级目录", cat1)
    cat3 = category_path.get("三级目录", cat1)

    # 产物格式选择
    output_format = _select_l2_output_format(cat1, selected_archetype)

    # 风格变量
    style = style_config.get("l2_topic_style", {})
    openings = style.get("preferred_openings", ["先讲真实事件或卡点。"])
    opening = random.choice(openings)

    skeleton = {
        "uid": uid,
        "domain_level_1": cat1,
        "domain_level_2": cat2,
        "domain_level_3": cat3,
        "expert_profile": "5-8年",
        "business_scenario": "",
        "trigger_event": "",
        "materials_state": f"共{len(attachment_names)}份附件，口径不完全统一，需交叉核验",
        "main_workflow": " → ".join(selected_archetype.get("flow", [])),
        "single_core_goal": "",
        "key_constraints": [
            "必须基于附件中的真实数据，不得编造",
            "不确定信息需单独列出待核验清单",
            "产物需可编辑、可交付",
        ],
        "data_or_source_constraints": [],
        "calculation_or_formula_constraints": [],
        "output_format": output_format,
        "output_content": "",
        "acceptance_points": [],
        "failure_handling": "数据不足时标注缺口，不编造；无法判断时说明需要补充的材料",
        "no_fabrication_boundary": "禁止编造数据、法规、链接、公司名、API、执行结果",
        "attachments_needed": attachment_names,
        "attachment_roles": attachment_roles,
        "human_review_points": [
            "关键事实核验",
            "计算口径确认",
            "结论合理性判断",
        ],
        "_archetype": archetype or list(all_archetypes.keys())[0] if all_archetypes else "",
        "_style_opening": opening,
        "_has_attachments": has_attachments,
        "_generated_at": datetime.now().isoformat(),
    }

    return skeleton


def _select_l2_output_format(category: str, archetype: Dict) -> str:
    """根据分类和archetype选择L2产物格式"""
    archetype_name = archetype.get("flow", [])
    flow_str = " ".join(archetype_name)

    if any(kw in flow_str for kw in ["Word", "报告", "DOCX", "legal", "legal_analysis"]):
        return "DOCX/Word"
    if any(kw in flow_str for kw in ["XLSX", "测算", "Excel", "估值"]):
        return "XLSX/Excel"
    if any(kw in flow_str for kw in ["HTML", "看板", "dashboard"]):
        return "HTML/HTML数据看板"
    if any(kw in flow_str for kw in ["PPTX", "汇报", "演示"]):
        return "PPTX/PPTX演示文稿"
    if any(kw in flow_str for kw in ["JSON", "配置", "规则表"]):
        return "JSON/JSON数据文件"
    if any(kw in flow_str for kw in ["Markdown", "复盘"]):
        return "Markdown/Markdown简报"

    # 默认根据分类
    if "投资" in category or "金融" in category:
        return "DOCX/Word + XLSX/Excel"
    if "法律" in category:
        return "DOCX/Word"
    if "教育" in category:
        return "DOCX/Word"
    return "DOCX/Word"
