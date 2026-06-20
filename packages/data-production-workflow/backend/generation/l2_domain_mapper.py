"""
v3.3 L2领域映射器 — 使用9大类目完整三级体系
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


def map_l2_domain(
    cat1: str,
    topic_text: str = "",
    attachment_titles: List[str] = None,
    task_description: str = "",
) -> Dict[str, str]:
    """
    映射L2三级目录。基于附件主题和任务描述选择最匹配的二级/三级。
    返回 {"一级目录": ..., "二级目录": ..., "三级目录": ...}
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    domain_config = load_yaml_config(os.path.join(BASE, "config", "l2_domain_categories.yaml"))
    categories = domain_config.get("categories", {})

    if attachment_titles is None:
        attachment_titles = []

    combined = f"{topic_text} {' '.join(attachment_titles)} {task_description}"

    # 如果cat1不在9大类目中，根据内容重新判断
    if cat1 not in categories:
        cat1 = _infer_cat1(combined, categories)

    # 获取该一级类目下的二级选项
    cat_data = categories.get(cat1, {})
    level2_options = cat_data.get("二级", {})

    if not level2_options:
        return {"一级目录": cat1, "二级目录": cat1, "三级目录": cat1}

    # 匹配最合适的二级类目
    best_l2 = _match_level(combined, level2_options)
    if not best_l2:
        best_l2 = list(level2_options.keys())[0]

    # 获取三级场景
    l2_data = level2_options.get(best_l2, {})
    scenario = l2_data.get("场景", best_l2) if isinstance(l2_data, dict) else str(l2_data)

    # 三级：从场景描述中取关键短语
    cat3 = _extract_cat3(scenario, combined)

    return {
        "一级目录": cat1,
        "二级目录": best_l2,
        "三级目录": cat3,
    }


def _infer_cat1(combined: str, categories: dict) -> str:
    """从内容推断一级类目"""
    signals = {
        "教育科研与生命科学": ["教育", "课程", "招生", "大学", "高校", "本科", "学术", "文献", "医学", "临床", "药物", "医疗器械"],
        "法律、政务与公共服务": ["法律", "工伤", "赔偿", "诉讼", "合同", "法条", "政策", "政务", "公共服务", "合规"],
        "投资战略、专业服务与企业经营": ["投资", "尽调", "估值", "并购", "赛道", "战略", "供应链", "预算", "ROI"],
        "品牌市场与电商零售": ["品牌", "电商", "营销", "零售", "消费者", "广告", "种草", "直播"],
        "金融服务与财富投研": ["金融", "量化", "风控", "保险", "税务", "财富", "信托", "估值", "回测"],
        "房地产与大宗资产": ["房产", "置换", "购房", "二手房", "限购", "贷款", "公积金", "投拓", "可研"],
        "互联网与平台业务": ["运营", "复盘", "归因", "用户分层", "产品研究", "评测", "平台"],
        "科技软件与AI工作流": ["SaaS", "AI", "agent", "自动化", "知识库", "代码", "技术方案"],
        "游戏与互动内容": ["游戏", "玩法", "关卡", "demo", "互动", "留存", "付费"],
    }
    best_cat = "投资战略、专业服务与企业经营"  # default
    best_score = 0
    for cat, keywords in signals.items():
        score = sum(1 for kw in keywords if kw in combined)
        if score > best_score:
            best_score = score
            best_cat = cat
    return best_cat


def _match_level(combined: str, options: dict) -> str:
    """匹配最合适的二级类目"""
    best = ""
    best_score = 0
    for name, data in options.items():
        scenario = data.get("场景", name) if isinstance(data, dict) else str(data)
        # 关键词匹配
        keywords = set()
        for kw in name.split("与") + scenario.replace("、", " ").replace("/", " ").split():
            if len(kw) >= 2:
                keywords.add(kw)
        score = sum(1 for kw in keywords if kw in combined)
        if score > best_score:
            best_score = score
            best = name
    return best


def _extract_cat3(scenario: str, combined: str) -> str:
    """从场景描述中提取最相关的三级关键词"""
    # 场景描述通常以"、"分隔多个子场景
    parts = [p.strip() for p in scenario.replace("，", "、").split("、") if p.strip()]
    # 找最匹配的部分
    best = parts[0] if parts else scenario[:30]
    for part in parts:
        part_kws = part[:10]
        if part_kws and part_kws in combined:
            best = part
            break
    return best[:40]


def validate_domain(domain: Dict[str, str]) -> Tuple[bool, List[str]]:
    """验证领域映射是否合格"""
    issues = []
    cat1 = domain.get("一级目录", "")
    cat2 = domain.get("二级目录", "")
    cat3 = domain.get("三级目录", "")

    if cat1 == cat2 == cat3:
        issues.append("[HARD] 一二三级目录完全相同，领域映射失败")
    if cat2 and cat2 == cat1:
        issues.append("[HARD] 二级目录与一级目录相同，未细化到具体工作类型")
    if cat3 and (cat3 == cat1 or cat3 == cat2):
        issues.append("[WARN] 三级目录可能不够具体，建议细化到场景")

    return len([i for i in issues if "[HARD]" in i]) == 0, issues
