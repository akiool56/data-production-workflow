"""
v3.3 L2产物规划器 — 为L2题目生成具体的产物格式和内容描述
v3.4 改进：LLM驱动的差异化产物描述 + 格式轮换
"""
import os
import random
from typing import Dict, Optional


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def plan_l2_product(
    skeleton: Dict,
    category: str,
    archetype_name: str = "",
    llm_client=None,
    uid: str = "",
    used_formats: list = None,
) -> Dict[str, str]:
    """
    根据骨架和分类规划产物格式和内容。
    使用LLM生成任务特定的产物描述，避免模板化。
    支持格式轮换（基于UID尾数）和已用格式回避。
    返回 {"format": "DOCX/Word", "content": "具体的产物内容描述"}
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    product_config = load_yaml_config(os.path.join(BASE, "config", "l2_product_rules.yaml"))
    l2_product_rules = product_config.get("l2_product_rules", {})

    main_workflow = skeleton.get("main_workflow", "")
    constraints = skeleton.get("key_constraints", [])
    single_core_goal = skeleton.get("single_core_goal", "")
    business_scenario = skeleton.get("business_scenario", "")

    # ====== 确定产物格式（轮换 + 已用回避） ======
    all_formats = ["DOCX/Word", "XLSX/Excel", "HTML/看板", "PPTX/演示", "Markdown/简报", "JSON/数据"]
    task_type = _infer_task_type(category, main_workflow)

    # 基于UID尾数决定格式基底
    uid_num = 0
    try:
        uid_num = int(str(uid).split("_")[-1]) if uid else 0
    except:
        uid_num = 0

    # 格式轮换：UID尾数 % 6
    fmt_index = uid_num % 6
    base_format = all_formats[fmt_index]

    # 如果这种格式在已用格式中已出现2次以上，选其他格式
    if used_formats:
        fmt_count = sum(1 for f in used_formats if f == base_format)
        if fmt_count >= 2:
            # 选一个没怎么用过的格式
            available = [f for f in all_formats if used_formats.count(f) < 2]
            if available:
                base_format = available[uid_num % len(available)]
            else:
                # 都用过了，回退到轮换
                base_format = all_formats[(fmt_index + 1) % len(all_formats)]

    fmt = base_format

    # ====== 使用LLM生成任务特定的产物描述 ======
    product_content = ""

    if llm_client:
        constraints_str = "\n".join(constraints[:5]) if constraints else "无特殊约束"
        prompt = f"""你是一个行业解决方案架构师。根据以下L2任务骨架，用2-3句话（60-100字）描述这个任务需要产出的具体交付物。

规则：
- 不要套用通用模板，必须针对具体任务
- 写清楚"要产出什么格式的什么文件，包含哪些具体章节/表格/模块"
- 将格式(s)自然融入描述中

任务分类：{category}
主流程：{main_workflow[:200]}
核心目标：{single_core_goal[:200]}
场景描述：{business_scenario[:200]}
关键约束：{constraints_str}
产物格式：{fmt}

输出示例格式（参考，不要照抄）：
"Word格式的跨境电商合规风险排查报告，需包含法规适用性矩阵、企业自评清单和整改优先级排序表"
"Excel格式的某SaaS公司客户留存分析测算模型，需包含同期群留存表、流失原因分类统计和干预方案ROI测算"
"HTML交互式看板，展示某城市营商环境指标对比，需包含区级排名筛选、指标趋势图和异常值标注"

直接输出产物描述（60-100字）："""

        try:
            result = llm_client.chat("你是行业解决方案架构师。", prompt, temperature=0.7, max_tokens=200)
            product_content = str(result).strip().rstrip("。，；")
            if len(product_content) < 15 or len(product_content) > 200:
                product_content = ""
        except Exception:
            pass

    # LLM生成失败时，fallback到配置模板（差异化版）
    if not product_content:
        preferred = l2_product_rules.get("preferred_by_task", {}).get(task_type, {})
        if isinstance(preferred, dict):
            content_template = preferred.get("content", "")
        else:
            content_template = ""

        desc_parts = []
        if content_template:
            desc_parts.append(content_template)

        desc_parts.append("产物需可编辑、可交付、可继续修改。")

        if "DOCX" in fmt:
            docx_req = l2_product_rules.get("docx_requirements", {})
            desc_parts.append("需包含结构化章节、核心表格或清单、证据说明或引用来源、风险边界和局限性说明。")
        elif "XLSX" in fmt:
            xlsx_req = l2_product_rules.get("xlsx_requirements", {})
            desc_parts.append("需包含来源表、假设表、测算表和汇总表。公式需可追溯，不应将应计算内容写死为静态值。")
        elif "HTML" in fmt:
            html_req = l2_product_rules.get("html_requirements", {})
            desc_parts.append("需可打开、可编辑、含交互状态。需包含空状态或错误状态处理。移动端可读。")
        elif "JSON" in fmt:
            desc_parts.append("需字段完整、结构规范、可被程序读取。")
        elif "PPTX" in fmt:
            desc_parts.append("需包含封面、议程、核心分析页、附录。每页有标题和要点，图表清晰。")
        elif "Markdown" in fmt:
            desc_parts.append("需结构清晰、含表格和代码块（若需要）、可直接阅读。")

        desc_parts.append("完成产物后需进行结构、证据、计算、格式和幻觉自检。")
        product_content = " ".join(desc_parts)

    return {
        "format": fmt,
        "content": product_content,
        "_task_type": task_type,
    }


def _infer_task_type(category: str, main_workflow: str) -> str:
    """从分类和主流程推断任务类型"""
    combined = f"{category} {main_workflow}"

    if any(kw in combined for kw in ["法律", "合规", "赔偿", "法务"]):
        return "legal_analysis"
    if any(kw in combined for kw in ["投资", "尽调", "估值", "并购", "投委会"]):
        return "investment_memo"
    if any(kw in combined for kw in ["运营", "增长", "复盘", "GMV", "转化"]):
        return "operations_review"
    if any(kw in combined for kw in ["数据看板", "可视化", "dashboard", "图表"]):
        return "dashboard"
    if any(kw in combined for kw in ["产品", "PRD", "原型", "需求"]):
        return "product_workflow"
    if any(kw in combined for kw in ["教育", "学术", "课程", "认证"]):
        return "education_strategy"
    if any(kw in combined for kw in ["金融", "量化", "测算", "财务"]):
        return "finance_or_quant"
    if any(kw in combined for kw in ["合规", "监管", "整改", "风险"]):
        return "compliance"

    return "operations_review"
