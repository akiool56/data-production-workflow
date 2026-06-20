"""
v3.3 站内深度搜索 — 对高价值站点做site搜索+二跳链接抽取
"""
import os
import re
from typing import List, Dict
from urllib.parse import urljoin, urlparse


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def search_within_site(
    base_url: str,
    keywords: List[str],
    max_results: int = 10,
) -> List[Dict]:
    """
    在指定站点内搜索。
    对gov.cn、caict.ac.cn、sse.com.cn等高价值站点做site搜索。
    """
    domain = urlparse(base_url).netloc or base_url
    results = []

    for keyword in keywords[:5]:
        if len(results) >= max_results:
            break
        query = f"{keyword} site:{domain} filetype:pdf"
        try:
            from ddgs import DDGS
            with DDGS() as ddgs:
                for r in ddgs.text(query, max_results=5):
                    url = r.get("href", "")
                    if domain in url:
                        results.append({
                            "url": url,
                            "title": r.get("title", ""),
                            "snippet": r.get("body", "")[:200],
                            "source": f"site_search:{domain}",
                            "keyword": keyword,
                        })
        except Exception:
            continue

    return results[:max_results]


def extract_links_from_page(url: str, file_types: List[str] = None) -> List[str]:
    """
    从页面中抽取PDF/XLSX/DOCX等文件链接（二跳链接）。
    """
    if file_types is None:
        file_types = [".pdf", ".xlsx", ".xls", ".docx", ".doc", ".csv"]

    try:
        import requests
        from bs4 import BeautifulSoup
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, 'html.parser')
        links = []
        for a in soup.find_all('a', href=True):
            href = a['href']
            full_url = urljoin(url, href)
            if any(full_url.lower().endswith(ft) for ft in file_types):
                links.append(full_url)
        return list(set(links))[:20]
    except Exception:
        return []


def deep_search_government_site(
    category_keywords: List[str],
    max_links: int = 20,
) -> List[Dict]:
    """
    对政府网站做深度搜索：先搜索报告目录页，再抽取PDF链接。
    """
    gov_sites = [
        "https://www.stats.gov.cn",
        "https://www.caict.ac.cn",
        "https://www.mofcom.gov.cn",
        "https://www.ndrc.gov.cn",
        "https://www.miit.gov.cn",
        "https://www.moe.gov.cn",
        "https://www.nhc.gov.cn",
    ]

    all_links = []
    for site in gov_sites[:5]:
        if len(all_links) >= max_links:
            break
        for kw in category_keywords[:3]:
            search_results = search_within_site(site, [kw], max_results=3)
            for r in search_results[:2]:
                # 二跳链接抽取
                pdf_links = extract_links_from_page(r["url"])
                for link in pdf_links:
                    all_links.append({
                        "url": link,
                        "title": r.get("title", ""),
                        "snippet": r.get("snippet", ""),
                        "source": f"deep_search:{site}",
                        "keyword": kw,
                    })
                    if len(all_links) >= max_links:
                        break

    return all_links[:max_links]
