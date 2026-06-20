"""
v3.3 搜索路由 — 资料池优先→权威源→DDGS→站内搜索→浏览器兜底
"""
import os
import random
from typing import List, Dict, Optional, Tuple
from datetime import datetime

# 尝试导入项目内模块
try:
    from backend.search.query_planner import build_query_matrix
    from backend.search.search_result_ranker import rank_search_result, extract_domain
except ImportError:
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from backend.search.query_planner import build_query_matrix
    from backend.search.search_result_ranker import rank_search_result, extract_domain


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def route_search(
    category_name: str,
    scenario: str = "",
    n_target: int = 2,
    topic_keywords: Optional[Dict[str, str]] = None,
    visited_domains: Optional[List[str]] = None,
    max_foreign: int = 1,
) -> Tuple[List[Dict], dict]:
    """
    多源搜索路由。
    返回 (candidate_links, stats)
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    stats = {"source_pool_hits": 0, "ddgs_hits": 0, "site_search_hits": 0, "total": 0}

    if visited_domains is None:
        visited_domains = []

    # Step 1: 检查本地资料池
    source_pool = _load_source_pool(BASE)
    pool_results = _search_source_pool(source_pool, category_name, scenario, n_target)
    stats["source_pool_hits"] = len(pool_results)
    if len(pool_results) >= n_target:
        return pool_results[:n_target], stats

    # Step 2: DDGS搜索
    ddgs_results = _ddgs_search(category_name, scenario, topic_keywords, n_target * 3, visited_domains)
    stats["ddgs_hits"] = len(ddgs_results)

    # Step 3: 合并结果
    all_candidates = pool_results + ddgs_results
    stats["total"] = len(all_candidates)

    return all_candidates[:n_target * 3], stats


def _load_source_pool(BASE: str) -> List[Dict]:
    """从本地资料池加载"""
    pool_dir = os.path.join(BASE, "data", "source_pool")
    if not os.path.exists(pool_dir):
        return []
    records = []
    for fname in os.listdir(pool_dir):
        if fname.endswith(".json"):
            try:
                import json
                with open(os.path.join(pool_dir, fname), 'r', encoding='utf-8') as f:
                    records.append(json.load(f))
            except Exception:
                pass
    return records


def _search_source_pool(pool: List[Dict], category: str, scenario: str, n: int) -> List[Dict]:
    """从资料池中搜索匹配的附件"""
    matches = []
    cat_keywords = set(category.replace("与", " ").replace("、", " ").split())
    for record in pool:
        record_text = f"{record.get('title','')} {record.get('main_topics','')} {record.get('usable_for','')}"
        score = sum(1 for kw in cat_keywords if kw in record_text)
        if score >= 1:
            record["_match_score"] = score
            record["_source"] = "资料池"
            matches.append(record)
    matches.sort(key=lambda x: x.get("_match_score", 0), reverse=True)
    return matches[:n]


def _ddgs_search(
    category: str,
    scenario: str,
    topic_keywords: Optional[Dict],
    n_results: int,
    visited_domains: List[str],
) -> List[Dict]:
    """DDGS搜索"""
    try:
        queries = build_query_matrix(category, scenario, topic_keywords, n_queries=40)
    except Exception:
        queries = [{"query": f"{category} 行业报告 filetype:pdf", "level": "L1", "source": "fallback"}]

    # 只用上级别的query（L4和L5跳过如果已有足够中文结果）
    priority_queries = [q for q in queries if q["level"] in ("L1_权威中文", "L2_站点限定", "L3_数据源")][:20]
    if len(priority_queries) < 10:
        priority_queries = queries[:15]

    results = []
    seen = set(visited_domains)

    for q in priority_queries:
        if len(results) >= n_results:
            break
        try:
            from ddgs import DDGS
            with DDGS() as ddgs:
                for r in ddgs.text(q["query"], max_results=5):
                    domain = extract_domain(r.get("href", ""))
                    if domain and domain not in seen:
                        cat_keywords = category.replace("与", " ").split()
                        ranked = rank_search_result(
                            {"url": r.get("href", ""), "title": r.get("title", ""), "snippet": r.get("body", "")[:200]},
                            cat_keywords, seen,
                        )
                        if ranked.get("_passed_threshold"):
                            ranked["_source"] = "DDGS"
                            ranked["_query"] = q["query"]
                            results.append(ranked)
                            seen.add(domain)
        except Exception:
            continue

    return results
