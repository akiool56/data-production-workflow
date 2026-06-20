"""
v3.3 题目质量检测器 — 核心任务、内部约束、分析价值检测
"""
import re
import os
from typing import List, Tuple, Dict, Any


def normalize_topic_text(topic_input: Any) -> str:
    """
    统一将输入转为质量检测用的文本字符串。
    兼容 str、dict（自动提取题面字段）、None 等输入。

    提取优先级: 题目 > question > topic > title > task_description > prompt > content
    """
    if isinstance(topic_input, str):
        return topic_input
    if isinstance(topic_input, dict):
        for key in ("题目", "question", "topic", "title", "task_description", "prompt", "content"):
            val = topic_input.get(key)
            if isinstance(val, str) and len(val.strip()) > 10:
                return val
        # 兜底：返回第一个字符串值
        for val in topic_input.values():
            if isinstance(val, str) and len(val) > 50:
                return val
        return ""
    if topic_input is None:
        return ""
    try:
        return str(topic_input)
    except Exception:
        return ""


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def check_topic_quality(topic_text: str, task_type: str = "", has_attachments: bool = True) -> Tuple[bool, List[str]]:
    """
    检查题目质量。
    返回 (passed, issues).
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    config = load_yaml_config(os.path.join(BASE, "config", "topic_quality_rules.yaml"))
    issues = []

    # 1. L1/L2/L3 字样检测
    if re.search(r'[Ll]\s*[123]', topic_text):
        issues.append("[FAIL] 题目中出现L1/L2/L3字样")

    # 2. 纯查询检测
    simple_query = ["查一下", "搜一下", "帮我查", "帮我搜", "查一查"]
    for m in simple_query:
        if m in topic_text[:200]:
            issues.append("[FAIL] 疑似简单查证题")
            break

    # 3. 纯公式检测
    calc_signals = ["计算出", "计算公式", "套公式", "代入公式"]
    calc_count = sum(1 for p in calc_signals if p in topic_text)
    if calc_count >= 2 and "分析" not in topic_text:
        issues.append("[FAIL] 疑似纯公式计算")

    # 4. 多核心任务检测 — 同时出现多个并列需求
    parallel_tasks = ["第一.*第二.*第三", "1\\.\\s.*2\\.\\s.*3\\.", "一是.*二是.*三是"]
    for pattern in parallel_tasks:
        if re.search(pattern, topic_text):
            issues.append("[WARN] 可能包含多个并列核心任务")

    # 5. 分板块检测
    section_labels = ["背景约束", "任务要求", "输出要求", "背景：", "任务：", "输出："]
    section_hits = [l for l in section_labels if l in topic_text]
    if len(section_hits) >= 2:
        issues.append("[WARN] 题目分板块（出现了多个分段标签）")

    # 6. 时间锚点滥用检测
    if re.search(r'2026年\d*月', topic_text):
        time_sensitive = ["报告", "数据", "政策", "法规", "趋势", "年报", "季报", "最新", "当前", "本次"]
        if not any(kw in topic_text[:300] for kw in time_sensitive):
            issues.append("[WARN] 可能强加了不必要的时间锚点")

    # 7. 概念错位检测
    concept_pairs = [("碳中和", "办活动"), ("ESG", "摆摊")]
    for big, small in concept_pairs:
        if big in topic_text and small in topic_text:
            issues.append(f"[FAIL] 概念错位: {big}+{small}")

    # 8. 虚构实体检测
    fictional = ["科技有限公司", "互娱", "云途", "星域", "素颜纪", "幻界", "幻星",
                 "闪购优鲜", "纪元", "天域", "灵境", "玄机", "时空", "传说", "重启",
                 "深渊回响", "归墟", "破晓", "无限", "星核", "源力", "幻境"]
    for fp in fictional:
        if fp in topic_text:
            issues.append(f"[FAIL] 虚构实体: {fp}")
            break

    # 9. 内部约束检测
    constraint_issues = _check_internal_constraints(topic_text, task_type)
    issues.extend(constraint_issues)

    # 10. 长度检测
    if len(topic_text) < 50:
        issues.append("[FAIL] 题目过短(<50字)")
    if len(topic_text) > 1000:
        issues.append("[WARN] 题目过长(>1000字)")

    # 总体判断
    failures = [i for i in issues if i.startswith("[FAIL]")]
    passed = len(failures) == 0
    return passed, issues


def _check_internal_constraints(topic_text: str, task_type: str) -> List[str]:
    """检测是否缺少关键内部约束"""
    issues = []
    text = topic_text.lower()

    # 投资类检测
    if any(kw in topic_text for kw in ["投资", "估值", "收购", "并购", "买入"]):
        if not any(kw in topic_text for kw in ["预算", "万元", "亿元", "亿", "万"]):
            issues.append("[WARN] 投资类题目缺少预算/金额约束")
        if not any(kw in topic_text for kw in ["收益率", "回报", "IRR", "ROI", "%"]):
            issues.append("[WARN] 投资类题目缺少收益率要求")

    # 运营归因检测
    if any(kw in topic_text for kw in ["运营", "增长", "转化", "留存", "复购", "GMV", "DAU", "MAU"]):
        if not any(kw in topic_text for kw in ["%", "百分点", "环比", "同比", "降至", "升至"]):
            issues.append("[WARN] 运营类题目缺少具体指标变化数据")

    # 合规检测
    if any(kw in topic_text for kw in ["合规", "法规", "监管", "违规", "广告法"]):
        if not any(kw in topic_text for kw in ["文案", "脚本", "页面", "宣传语", "话术"]):
            issues.append("[WARN] 合规类题目缺少待审核的具体内容")

    return issues
