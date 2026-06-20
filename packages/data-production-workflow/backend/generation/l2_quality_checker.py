"""
v3.3 L2质量检查器 — 对L2候选题进行硬失败/警告检测
含配置字段泄露、目录重复、核心目标为空等关键拦截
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


# 绝对禁止在题目正文出现的配置字段
CONFIG_FIELD_BLACKLIST = [
    "主流程：", "核心目标：", "约束：", "产物：",
    "约束条件：", "处理不确定信息：", "防编造边界：",
    "产物格式：", "产物内容：", "关键约束：",
    "主流程:", "核心目标:", "约束:", "产物:",
]

# 禁止出现在步骤中的内部角色标签
INTERNAL_ROLE_LABELS = [
    "policy_or_rule", "data_table", "case_or_benchmark",
    "internal_material", "evidence_source", "output_template",
]


def check_l2_quality(
    question: Dict,
    skeleton: Dict = None,
) -> Tuple[bool, List[str], List[str]]:
    """
    L2质量检查。
    返回 (passed, hard_failures, warnings)
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    quality_config = load_yaml_config(os.path.join(BASE, "config", "l2_quality_rules.yaml"))
    hard_fail_rules = quality_config.get("l2_quality_rules", {}).get("hard_fail", [])
    warning_rules = quality_config.get("l2_quality_rules", {}).get("warning", [])
    step_rules_config = load_yaml_config(os.path.join(BASE, "config", "l2_step_rules.yaml"))
    step_rules = step_rules_config.get("l2_step_rules", {})

    hard_failures = []
    warnings = []

    topic = question.get("题目", "")
    steps = question.get("做题关键步骤", "")
    checklist = question.get("打分checklist", "")
    output_format = question.get("产物格式标签", "")
    output_content = question.get("产物内容（总结概括）", "")
    attachments_field = question.get("相关附件", "")
    attachment_count = len([a for a in attachments_field.split(",") if a.strip()]) if attachments_field else 0

    # 硬失败检查
    if "L1" in topic or "L2" in topic or "L3" in topic:
        hard_failures.append("题目中出现L1/L2/L3字样")

    # 产物非空检查
    if not output_format or not output_format.strip():
        hard_failures.append("产物格式字段为空")
    if not output_content or not output_content.strip():
        hard_failures.append("产物内容字段为空")

    # 附件数量检查
    if attachment_count < 4:
        hard_failures.append(f"附件少于4个（当前{attachment_count}个）")

    # 步骤数量检查（从l2_step_rules.yaml读取阈值）
    step_min = step_rules.get("min_count", 5) if step_rules else 5
    step_max = step_rules.get("max_count", 9) if step_rules else 9
    if steps:
        step_lines = [s for s in steps.split("\n") if s.strip()]
        if len(step_lines) < step_min:
            hard_failures.append(f"步骤少于{step_min}条（当前{len(step_lines)}条）")
        if len(step_lines) > step_max:
            hard_failures.append(f"步骤超过{step_max}条（当前{len(step_lines)}条）")

    # checklist检查
    if checklist:
        cl_lines = [c for c in checklist.split("\n") if c.strip()]
        if len(cl_lines) < 7:
            hard_failures.append(f"checklist少于7条（当前{len(cl_lines)}条）")
        if len(cl_lines) > 10:
            hard_failures.append(f"checklist超过10条（当前{len(cl_lines)}条）")
        # 是否以"是否"开头（兼容带编号的格式如"1. 是否..."）
        not_starting = [c for c in cl_lines if "是否" not in c.strip()[:6]]
        if not_starting and len(not_starting) > len(cl_lines) // 2:
            hard_failures.append(f"checklist不以'是否'开头（{len(not_starting)}/{len(cl_lines)}条）")

    # 防编造条款检查（checklist≥10条且每条≥25字则豁免——已足够具体）
    if checklist:
        cl_lines_check = [c for c in checklist.split("\n") if c.strip()]
        cl_avg_len = sum(len(c) for c in cl_lines_check) / max(len(cl_lines_check), 1)
        has_anti_fab = any(kw in checklist for kw in ["编造", "幻觉", "虚构", "未提及", "不存在", "无法核验", "附件未提供", "不得生成"])
        if not has_anti_fab and not (len(cl_lines_check) >= 10 and cl_avg_len >= 30):
            hard_failures.append("checklist缺少防编造/防幻觉条款")

    # 产物自检检查
    if steps and "自检" not in steps and "检查" not in steps:
        warnings.append("步骤中缺少产物自检要求")

    # 多任务检查
    multi_task_signals = ["同时还需要", "另外还需要", "此外还需要", "此外还需"]
    for signal in multi_task_signals:
        if signal in topic:
            warnings.append(f"题目可能塞入多个平级任务: '{signal}'")

    # 附件描述过长检查
    if "附件1" in topic and "附件2" in topic and "附件3" in topic:
        warnings.append("题面中逐条介绍了多个附件，应将附件描述移到附件字段")

    # === v3.3.1: 新增硬拦截规则 ===

    # 1. 配置字段泄露检测
    for kw in CONFIG_FIELD_BLACKLIST:
        if kw in topic:
            hard_failures.append(f"[HARD] 题目正文出现配置字段标签: '{kw}'")
            break

    # 2. 核心目标为空或拼接痕迹
    if "核心目标：。" in topic or "核心目标：." in topic:
        hard_failures.append("[HARD] 核心目标字段为空（检测到'核心目标：。'）")
    if "核心目标：" in topic:
        # 检查是否后面跟着实质内容
        import re as _re
        match = _re.search(r'核心目标：(.+?)[。；\n]', topic)
        if match and len(match.group(1).strip()) < 5:
            hard_failures.append("[HARD] 核心目标内容过短或为空")

    # 3. 一二三级目录完全相同
    cat1 = question.get("题目领域一级目录", "")
    cat2 = question.get("题目领域二级目录", "")
    cat3 = question.get("题目领域三级目录", "")
    if cat1 and cat1 == cat2 == cat3:
        hard_failures.append("[HARD] 一二三级目录完全相同，领域映射失败")

    # 4. 步骤中出现内部角色标签
    if steps:
        for label in INTERNAL_ROLE_LABELS:
            if label in steps:
                hard_failures.append(f"[HARD] 步骤中出现内部角色标签: '{label}'")
                break

    # 5. 题目像流程配置说明（检测多个配置字段同时出现）
    config_field_count = sum(1 for kw in CONFIG_FIELD_BLACKLIST if kw in topic)
    if config_field_count >= 2:
        hard_failures.append(f"[HARD] 题目像流程配置说明（{config_field_count}个配置字段泄露）")

    # 6. checklist泛化检测 — 检查是否每条都太像模板
    if checklist:
        cl_lines = [c for c in checklist.split("\n") if c.strip()]
        # 过于通用的checklist开头模式
        boilerplate_starts = [
            "是否完成主流程", "是否正确使用指定附件", "是否完成指定产物",
            "是否对产物进行了结构", "是否区分了事实",
        ]
        boilerplate_count = sum(1 for cl in cl_lines for bs in boilerplate_starts if cl.startswith(bs))
        # 如果一半以上都是模板开头，说明太泛化
        if len(cl_lines) >= 5 and boilerplate_count >= len(cl_lines) * 0.6:
            hard_failures.append(f"[HARD] checklist过于泛化（{boilerplate_count}/{len(cl_lines)}条为通用模板）")
        # 如果所有条目都没有25字以上的具体描述
        short_generic = sum(1 for cl in cl_lines if len(cl) < 20)
        if short_generic >= len(cl_lines) * 0.7:
            hard_failures.append(f"[HARD] checklist条目过短缺具体内容（{short_generic}/{len(cl_lines)}条<25字）")

    # 7. 产物内容不够具体
    if output_content:
        specific_signals = ["章节", "表格", "图谱", "路线图", "清单", "测算", "模块", "字段"]
        has_specific = any(s in output_content for s in specific_signals)
        if not has_specific and len(output_content) < 60:
            hard_failures.append("[HARD] 产物内容不够具体，缺少章节/表格/图谱等可验收描述")

    passed = len(hard_failures) == 0

    return passed, hard_failures, warnings
