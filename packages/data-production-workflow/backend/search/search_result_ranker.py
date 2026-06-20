"""
v3.3 搜索结果打分器 — 多维度评分，设定下载门槛
"""
import re
from typing import Dict, List, Optional
from urllib.parse import urlparse


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


# 权威域名分值
AUTHORITY_SCORES = {
    "gov.cn": 25,
    "stats.gov.cn": 25,
    "caict.ac.cn": 25,
    "nmpa.gov.cn": 25,
    "cmde.org.cn": 25,
    "sse.com.cn": 25,
    "szse.cn": 25,
    "hkexnews.hk": 25,
    "pbc.gov.cn": 25,
    "nfra.gov.cn": 23,
    "csrc.gov.cn": 25,
    "moe.gov.cn": 23,
    "nhc.gov.cn": 23,
    "mofcom.gov.cn": 23,
    "samr.gov.cn": 23,
    "ndrc.gov.cn": 23,
    "miit.gov.cn": 23,
    "edu.cn": 18,
    "org.cn": 15,
    "com.cn": 12,
}


def extract_domain(url: str) -> str:
    try:
        return urlparse(url).netloc or ""
    except Exception:
        return ""


def score_source_authority(domain: str) -> int:
    """0-25分"""
    for known, score in AUTHORITY_SCORES.items():
        if domain.endswith(known):
            return score
    if any(domain.endswith(s) for s in [".cn"]):
        return 8
    return 3


def score_title_relevance(title: str, category_keywords: List[str]) -> int:
    """0-20分 — 标题与分类关键词匹配度"""
    if not title:
        return 0
    score = 0
    title_lower = title.lower()
    for kw in category_keywords:
        if kw.lower() in title_lower:
            score += 5
    return min(score, 20)


def score_snippet_relevance(snippet: str, category_keywords: List[str]) -> int:
    """0-15分"""
    if not snippet:
        return 0
    score = 0
    snippet_lower = snippet.lower()
    for kw in category_keywords:
        if kw.lower() in snippet_lower:
            score += 3
    return min(score, 15)


def score_file_type_likelihood(url: str, title: str, snippet: str) -> int:
    """0-15分 — 猜测是否真的是目标文件类型"""
    score = 10
    combined = f"{url} {title} {snippet}".lower()
    if ".pdf" in url.lower():
        score += 5
    if any(x in combined for x in ["报告", "report", "年报", "annual report", "白皮书", "white paper"]):
        score += 3
    if any(x in combined for x in ["下载", "download", "附件", "attachment"]):
        score += 2
    return min(score, 15)


def score_year_relevance(title: str, snippet: str, target_year: int = 2026) -> int:
    """0-10分"""
    score = 5
    combined = f"{title} {snippet}"
    years = re.findall(r'20\d{2}', combined)
    if not years:
        return 3
    year_ints = [int(y) for y in years]
    recent = max(year_ints)
    if recent >= target_year - 1:
        score = 10
    elif recent >= target_year - 2:
        score = 8
    elif recent >= target_year - 4:
        score = 5
    else:
        score = 2
    return score


def score_domain_trust(domain: str) -> int:
    """0-10分"""
    blacklist_domains = [
        "doc88.com", "wenku.baidu.com", "book118.com", "renrendoc.com",
        "taodocs.com", "zhihu.com", "weibo.com", "baijiahao.baidu.com",
        "mp.weixin.qq.com", "slideshare.net", "scribd.com", "coursehero.com",
    ]
    for bad in blacklist_domains:
        if bad in domain:
            return 0
    return 8


def penalty_duplicate(domain: str, seen_domains: set) -> int:
    """0到-30分 — 同域名已出现的惩罚"""
    if domain in seen_domains:
        return -20
    return 0


def penalty_media_noise(title: str, snippet: str) -> int:
    """0到-20分 — 媒体/新闻噪音惩罚"""
    combined = f"{title} {snippet}".lower()
    media_signals = ["新闻", "news", "报道", "热点", "资讯", "快讯", "评论", "社论"]
    hits = sum(1 for s in media_signals if s in combined)
    if hits >= 3:
        return -20
    elif hits >= 2:
        return -10
    return 0


def rank_search_result(
    result: Dict,
    category_keywords: List[str],
    seen_domains: set,
    target_year: int = 2026,
) -> Dict:
    """
    对单个搜索结果打分，返回带分数的结果。
    阈值：普通55分，权威域名45分，未知域名70分。
    """
    url = result.get("url", "")
    title = result.get("title", "")
    snippet = result.get("snippet", "")
    domain = extract_domain(url)

    scores = {
        "source_authority": score_source_authority(domain),
        "title_relevance": score_title_relevance(title, category_keywords),
        "snippet_relevance": score_snippet_relevance(snippet, category_keywords),
        "file_type_likelihood": score_file_type_likelihood(url, title, snippet),
        "year_relevance": score_year_relevance(title, snippet, target_year),
        "domain_trust": score_domain_trust(domain),
        "duplicate_penalty": penalty_duplicate(domain, seen_domains),
        "media_noise_penalty": penalty_media_noise(title, snippet),
    }

    total = sum(scores.values())

    # 判断是否通过
    is_authoritative = domain.endswith(("gov.cn", "sse.com.cn", "szse.cn", "caict.ac.cn", "nmpa.gov.cn"))
    threshold = 45 if is_authoritative else (70 if not domain.endswith(".cn") else 55)
    passed = total >= threshold

    return {
        **result,
        "_domain": domain,
        "_scores": scores,
        "_total_score": total,
        "_passed_threshold": passed,
        "_is_authoritative": is_authoritative,
    }
