"""
v3.3 查询矩阵生成器
从分类域 + 场景信息生成30-60条候选搜索词，按5级优先级排序
"""
import random
from datetime import datetime
from typing import List, Dict, Optional


def load_yaml_config(path: str) -> dict:
    """加载YAML配置，fallback到空dict"""
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def build_query_matrix(
    category_name: str,
    scenario: str = "",
    topic_keywords: Optional[Dict[str, str]] = None,
    n_queries: int = 50,
) -> List[Dict[str, str]]:
    """
    为给定分类和场景生成查询矩阵。
    返回按优先级排序的(query, level, source_type)列表。
    """
    import os
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # 加载配置
    cat_config = load_yaml_config(os.path.join(BASE, "config", "category_search_domains.yaml"))
    matrix_rules = load_yaml_config(os.path.join(BASE, "config", "query_matrix_rules.yaml"))
    whitelist_config = load_yaml_config(os.path.join(BASE, "config", "source_whitelist.yaml"))

    year = datetime.now().year
    cats = cat_config.get("categories", {})
    cat_data = cats.get(category_name, {})

    # 基础词
    cn_terms = cat_data.get("search_terms_cn", [f"{category_name} 行业报告"])
    en_terms = cat_data.get("search_terms_en", [f"{category_name} industry report"])
    site_limits = cat_data.get("site_limits", ["gov.cn", "com.cn", "edu.cn"])
    priority_sources = cat_data.get("priority_sources", [])

    # 从场景提取关键词
    if topic_keywords:
        industry_word = topic_keywords.get("cn", category_name)
        scene_word = topic_keywords.get("scene", "")
        company_word = topic_keywords.get("company", "")
        competitor_word = topic_keywords.get("competitor", "")
    else:
        industry_word = category_name
        scene_word = ""
        company_word = ""
        competitor_word = ""

    queries = []

    # Level 1: 中文权威源 (30%)
    l1_count = int(n_queries * 0.30)
    for cn_term in cn_terms:
        queries.append({"query": f"{cn_term} filetype:pdf {year}", "level": "L1_权威中文", "source": "category_config"})
        if scene_word:
            queries.append({"query": f"{scene_word} {industry_word} 报告 filetype:pdf {year}", "level": "L1_权威中文", "source": "scene_derived"})
        queries.append({"query": f"{cn_term} 白皮书 filetype:pdf {year}", "level": "L1_权威中文", "source": "generic"})
        queries.append({"query": f"{cn_term} 统计公报 filetype:pdf {year}", "level": "L1_权威中文", "source": "generic"})
        queries.append({"query": f"{cn_term} 政策 指引 filetype:pdf {year-1}", "level": "L1_权威中文", "source": "generic"})
        if len(queries) >= l1_count:
            break

    # Level 2: site:限定搜索 (25%)
    l2_count = int(n_queries * 0.25)
    for cn_term in cn_terms[:3]:
        for site in random.sample(site_limits, min(3, len(site_limits))):
            queries.append({"query": f"{cn_term} filetype:pdf site:{site}", "level": "L2_站点限定", "source": f"site:{site}"})
            if scene_word:
                queries.append({"query": f"{scene_word} {industry_word} filetype:pdf site:{site}", "level": "L2_站点限定", "source": f"site:{site}"})
            if len([q for q in queries if q["level"] == "L2_站点限定"]) >= l2_count:
                break

    # Level 3: 数据源搜索 (25%)
    l3_count = int(n_queries * 0.25)
    if company_word:
        queries.append({"query": f"{company_word} 年报 PDF {year}", "level": "L3_数据源", "source": "company"})
        queries.append({"query": f"{company_word} 招股书 问询回复 PDF", "level": "L3_数据源", "source": "company"})
    if competitor_word:
        queries.append({"query": f"{competitor_word} 年报 PDF {year}", "level": "L3_数据源", "source": "competitor"})
    for source in priority_sources[:5]:
        queries.append({"query": f"{source} {industry_word} 报告 PDF {year}", "level": "L3_数据源", "source": source})
    if scene_word:
        queries.append({"query": f"{scene_word} 统计公报 PDF {year}", "level": "L3_数据源", "source": "scene"})
    while len([q for q in queries if q["level"] == "L3_数据源"]) < l3_count:
        queries.append({"query": f"{industry_word} 数据 统计 filetype:xlsx {year}", "level": "L3_数据源", "source": "generic"})

    # Level 4: 竞品和案例 (10%)
    l4_count = int(n_queries * 0.10)
    if competitor_word:
        queries.append({"query": f"{competitor_word} {scene_word or industry_word} 官方发布", "level": "L4_竞品案例", "source": "competitor"})
        queries.append({"query": f"{competitor_word} 财报 {industry_word}", "level": "L4_竞品案例", "source": "competitor"})
    while len([q for q in queries if q["level"] == "L4_竞品案例"]) < l4_count:
        queries.append({"query": f"{industry_word} 案例 复盘 PDF {year}", "level": "L4_竞品案例", "source": "generic"})

    # Level 5: 英文备用 (10%)
    l5_count = int(n_queries * 0.10)
    for en_term in en_terms[:3]:
        queries.append({"query": f"{en_term} pdf {year}", "level": "L5_英文备用", "source": "category_config"})
    while len([q for q in queries if q["level"] == "L5_英文备用"]) < l5_count:
        queries.append({"query": f"{industry_word} market report pdf {year}", "level": "L5_英文备用", "source": "generic"})

    # 去重
    seen = set()
    unique = []
    for q in queries:
        if q["query"] not in seen:
            seen.add(q["query"])
            unique.append(q)

    # 随机打乱内部顺序但保持level顺序
    result = []
    for level in ["L1_权威中文", "L2_站点限定", "L3_数据源", "L4_竞品案例", "L5_英文备用"]:
        level_queries = [q for q in unique if q["level"] == level]
        random.shuffle(level_queries)
        result.extend(level_queries)

    return result[:n_queries]
