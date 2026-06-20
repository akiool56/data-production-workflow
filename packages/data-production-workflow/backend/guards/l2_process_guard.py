"""
v3.3 L2流程守卫 — 验证L2题目有完整的从材料到交付的流程链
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


def check_l2_process(
    question: Dict,
    skeleton: Dict = None,
) -> Tuple[bool, List[str]]:
    """
    检查L2题目是否有完整流程链。
    返回 (passed, issues)
    """
    issues = []

    topic = question.get("题目", "")
    steps = question.get("做题关键步骤", "")
    attachments = question.get("相关附件", "")

    # 1. 有材料读取环节
    material_keywords = ["附件", "材料", "资料", "文档", "文件", "报告", "数据"]
    has_material_read = any(kw in steps for kw in material_keywords) if steps else False
    if not has_material_read:
        issues.append("步骤中缺少附件/材料读取环节")

    # 2. 有分析或判断环节
    analysis_keywords = ["分析", "判断", "对比", "比较", "测算", "评估", "识别", "归类", "分层"]
    has_analysis = any(kw in steps for kw in analysis_keywords) if steps else False
    if not has_analysis:
        issues.append("步骤中缺少分析/判断环节")

    # 3. 有产物生成环节
    product_keywords = ["生成", "输出", "制作", "编写", "创建", "导出", "渲染"]
    has_product = any(kw in steps for kw in product_keywords) if steps else False
    if not has_product:
        issues.append("步骤中缺少产物生成环节")

    # 4. 有自检或核验环节
    check_keywords = ["自检", "检查", "核验", "验证", "复核", "校对"]
    has_self_check = any(kw in steps for kw in check_keywords) if steps else False
    if not has_self_check:
        issues.append("步骤中缺少产物自检/核验环节")

    # 5. 有不确��性处理
    uncertainty_keywords = ["不确定", "标注", "缺口", "待核验", "假设", "限制", "待确认"]
    has_uncertainty = any(kw in steps for kw in uncertainty_keywords) if steps else False
    if not has_uncertainty:
        issues.append("步骤中缺少不确定性处理/待核验标注")

    # 6. 关键判断留给人
    human_keywords = ["人工", "复核", "确认", "审批", "签字"]
    has_human_review = any(kw in (topic + steps) for kw in human_keywords)
    if not has_human_review:
        # 不强制但有提醒
        pass

    # 7. 流程链完整性
    if steps:
        step_lines = [s for s in steps.split("\n") if s.strip()]
        if len(step_lines) >= 8:
            # 检查前几步和后几步是否形成链条
            early_steps = " ".join(step_lines[:3])
            late_steps = " ".join(step_lines[-3:])
            if not any(kw in early_steps for kw in material_keywords):
                issues.append("前几步缺少材料读取，流程链不完整")
            if not any(kw in late_steps for kw in (check_keywords + uncertainty_keywords)):
                issues.append("后几步缺少自检或不确定性处理，流程链不完整")

    passed = len(issues) == 0
    return passed, issues
