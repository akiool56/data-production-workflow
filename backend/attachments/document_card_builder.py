"""
v3.3 Document Card 生成器 — 每个附件必须生成结构化卡片
"""
import hashlib
import os
from datetime import datetime
from typing import Dict, List, Optional


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def build_document_card(
    attachment_meta: Dict,
    content_preview: str = "",
    extraction_method: str = "",
    char_count: int = 0,
    category_context: str = "",
) -> Dict:
    """
    从附件元数据和提取内容生成 Document Card。
    """
    fname = attachment_meta.get("文件名", "")
    fmt = attachment_meta.get("格式", "")
    url = attachment_meta.get("来源URL", "")
    domain = attachment_meta.get("来源域名", "")
    title = attachment_meta.get("来源标题", "")
    source_hint = attachment_meta.get("来源机构", domain)
    download_status = attachment_meta.get("下载状态", "")

    # 计算hash
    content_hash = hashlib.sha256(content_preview.encode() if content_preview else fname.encode()).hexdigest()[:16]

    # 提取章节标题（从PDF目录标记中）
    chapter_titles = _extract_chapter_titles(content_preview)
    main_topics = _extract_main_topics(content_preview, title, category_context)
    key_data_points = _extract_key_data_points(content_preview)
    tables_detected = "表" in content_preview or "table" in content_preview.lower()
    charts_detected = "图" in content_preview or "Figure" in content_preview or "图表" in content_preview

    # 质量判断
    is_weak = char_count < 200 or download_status != "成功"
    is_navigation_page = _is_navigation_page(content_preview, fmt)

    # 适用范围
    usable_for = main_topics[:3] if main_topics else [category_context]
    not_suitable_for = []
    if is_weak:
        not_suitable_for.append("弱附件，内容不足200字")
    if is_navigation_page:
        not_suitable_for.append("导航页/首页，非实质内容")

    # 基础质量分
    quality_score = _estimate_quality_score(
        download_status=download_status,
        char_count=char_count,
        domain=domain,
        has_tables=tables_detected,
        has_charts=charts_detected,
        data_points_count=len(key_data_points),
    )

    card = {
        "file_name": fname,
        "title": title,
        "year": _extract_year(title, content_preview),
        "source": source_hint,
        "source_domain": domain,
        "url": url,
        "file_type": fmt,
        "real_file_type": fmt,
        "file_size": attachment_meta.get("文件大小", ""),
        "download_status": download_status,
        "openable": download_status == "成功",
        "text_extractable": char_count >= 100,
        "extracted_chars": char_count,
        "page_count": "",
        "sheet_names": [],
        "chapter_titles": chapter_titles,
        "main_topics": main_topics,
        "key_data_points": key_data_points,
        "tables_detected": tables_detected,
        "charts_detected": charts_detected,
        "usable_for": usable_for,
        "not_suitable_for": not_suitable_for,
        "quality_score": quality_score,
        "relevance_score": 50,
        "source_authority_score": _estimate_authority(domain),
        "content_hash": content_hash,
        "simhash": content_hash,
        "embedding_id": "",
        "reuse_status": "new",
        "failure_reason": attachment_meta.get("下载失败原因", ""),
        "is_weak": is_weak,
        "is_navigation_page": is_navigation_page,
        "generated_at": datetime.now().isoformat(),
    }

    return card


def _extract_chapter_titles(text: str) -> List[str]:
    """从文本中提取看起来像章节标题的行"""
    if not text:
        return []
    chapters = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if len(line) < 50 and any(kw in line for kw in ["第", "章", "节", "一", "二", "三", "1.", "2.", "3.", "目录", "前言", "摘要", "结论", "引言"]):
            chapters.append(line[:80])
    return chapters[:15]


def _extract_main_topics(text: str, title: str, category: str) -> List[str]:
    """提取主要话题"""
    topics = []
    if title and len(title) > 5:
        topics.append(title[:60])
    # 高频关键词
    keywords = ["市场", "行业", "政策", "数据", "趋势", "企业", "消费", "投资", "发展", "监管",
                "AI", "数字化", "供应链", "制造", "能源", "医药", "教育", "金融", "电商", "游戏"]
    found = []
    for kw in keywords:
        if kw in text[:500]:
            found.append(kw)
    topics.extend(found[:5])
    if not topics:
        topics.append(category)
    return topics[:8]


def _extract_key_data_points(text: str) -> List[str]:
    """提取关键数据点 — 包含数字和单位的句子"""
    if not text:
        return []
    import re
    points = []
    for line in text.splitlines()[:100]:
        line = line.strip()
        if re.search(r'\d+[\.\d]*\s*[万亿千百%个元年倍]', line) and len(line) > 10:
            points.append(line[:120])
    return points[:10]


def _is_navigation_page(text: str, fmt: str) -> bool:
    """判断是否为导航页"""
    if fmt not in ("html", "htm"):
        return False
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return True
    nav_signals = ["首页", "导航", "登录", "注册", "搜索", "菜单", "栏目", "频道", "首页", "关于我们", "联系我们"]
    short_line_count = sum(1 for l in lines if len(l) < 40 and any(s in l for s in nav_signals))
    return short_line_count / max(len(lines), 1) > 0.25


def _estimate_authority(domain: str) -> int:
    """估算来源权威性0-25"""
    if any(domain.endswith(d) for d in ["gov.cn", "sse.com.cn", "szse.cn", "caict.ac.cn", "nmpa.gov.cn"]):
        return 23
    if any(domain.endswith(d) for d in ["edu.cn", "org.cn"]):
        return 16
    if domain.endswith(".com.cn"):
        return 10
    return 5


def _estimate_quality_score(download_status, char_count, domain, has_tables, has_charts, data_points_count) -> int:
    """估算附件质量总分0-100"""
    score = 0
    if download_status == "成功":
        score += 20
    score += min(char_count // 100, 20)
    score += _estimate_authority(domain) // 5
    if has_tables:
        score += 10
    if has_charts:
        score += 10
    score += min(data_points_count * 2, 15)
    return min(score, 100)


def _extract_year(title: str, text: str) -> str:
    """提取年份"""
    import re
    combined = f"{title} {text[:500]}"
    years = re.findall(r'(20\d{2})', combined)
    if years:
        return max(years, key=lambda y: int(y))
    return str(datetime.now().year)
