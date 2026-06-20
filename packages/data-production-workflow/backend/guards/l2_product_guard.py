"""
v3.3 L2产物守卫 — 验证产物格式和内容符合L2要求
"""
import os
from typing import Dict, List, Tuple


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def check_l2_product(
    question: Dict,
) -> Tuple[bool, List[str]]:
    """
    检查L2产物是否可编辑、可交付、内容描述具体。
    返回 (passed, issues)
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    product_config = load_yaml_config(os.path.join(BASE, "config", "l2_product_rules.yaml"))
    rules = product_config.get("l2_product_rules", {})

    issues = []

    output_format = question.get("产物格式标签", "")
    output_content = question.get("产物内容（总结概括）", "")

    # 1. 非空检查
    if not output_format or not output_format.strip():
        issues.append("[HARD] 产物格式标签为空")
    if not output_content or not output_content.strip():
        issues.append("[HARD] 产物内容描述为空")

    # 2. 可编辑性检查
    if output_format:
        editable_formats = ["DOCX", "XLSX", "PPTX", "HTML", "Markdown", "JSON", "CSV", "YAML"]
        is_editable = any(ef in output_format for ef in editable_formats)
        if not is_editable:
            issues.append(f"[WARN] 产物格式'{output_format}'可能不可编辑")

    # 3. 内容描述具体性
    if output_content:
        description_must = rules.get("product_description_must_include", [])
        # 检查是否足够具体（至少30字）
        if len(output_content) < 30:
            issues.append("[HARD] 产物内容描述太短（<30字），不够具体")
        # 检查是否包含关键信息
        has_detail = any(kw in output_content for kw in ["包含", "需", "包括", "章节", "表格", "清单", "字段", "模块"])
        if not has_detail:
            issues.append("[WARN] 产物内容描述缺少具体细节")

    # 4. 格式特定检查
    if "HTML" in output_format:
        html_reqs = rules.get("html_requirements", {})
        if html_reqs.get("must_include_interaction_state"):
            has_interaction = any(kw in (output_content + question.get("题目", ""))
                                  for kw in ["交互", "状态", "空状态", "错误", "筛选", "hover", "点击"])
            if not has_interaction:
                issues.append("[WARN] HTML产物未提及交互状态或空/错误状态")

    if "XLSX" in output_format:
        xlsx_reqs = rules.get("xlsx_requirements", {})
        if xlsx_reqs.get("include_source_sheet"):
            has_source = any(kw in (output_content + question.get("题目", ""))
                           for kw in ["来源", "假设", "sheet", "表", "公式"])
            if not has_source:
                issues.append("[WARN] XLSX产物未提及来源表或假设表")

    if "DOCX" in output_format:
        docx_reqs = rules.get("docx_requirements", {})
        if docx_reqs.get("include_risk_and_limitations"):
            has_risk = any(kw in (output_content + question.get("题目", ""))
                         for kw in ["风险", "局限", "边界", "限制", "假设"])
            if not has_risk:
                issues.append("[WARN] DOCX产物未提及风险边界或局限性")

    hard_issues = [i for i in issues if i.startswith("[HARD]")]
    passed = len(hard_issues) == 0

    return passed, issues
