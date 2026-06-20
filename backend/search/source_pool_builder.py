"""
v3.3 资料池建设 — 从下载的附件构建和管理本地高质量资料池
"""
import os
import json
import hashlib
from datetime import datetime
from typing import Dict, List


def build_source_pool_entry(
    document_card: Dict,
    content_preview: str = "",
    category_context: str = "",
) -> Dict:
    """将Document Card转为资料池条目"""
    entry = {
        "pool_id": hashlib.md5((document_card.get("url", "") + document_card.get("title", "")).encode()).hexdigest()[:12],
        "title": document_card.get("title", ""),
        "url": document_card.get("url", ""),
        "source_domain": document_card.get("source_domain", ""),
        "file_type": document_card.get("file_type", ""),
        "main_topics": document_card.get("main_topics", []),
        "key_data_points": document_card.get("key_data_points", []),
        "chapter_titles": document_card.get("chapter_titles", []),
        "usable_for": document_card.get("usable_for", []),
        "not_suitable_for": document_card.get("not_suitable_for", []),
        "quality_score": document_card.get("quality_score", 0),
        "relevance_score": document_card.get("relevance_score", 0),
        "source_authority_score": document_card.get("source_authority_score", 0),
        "is_weak": document_card.get("is_weak", False),
        "content_hash": document_card.get("content_hash", ""),
        "content_preview": content_preview[:500],
        "category": category_context,
        "added_at": datetime.now().isoformat(),
        "reuse_count": 0,
        "last_used_at": "",
    }
    return entry


def save_to_source_pool(BASE_DIR: str, entry: Dict):
    """保存资料池条目到JSON文件"""
    pool_dir = os.path.join(BASE_DIR, "data", "source_pool")
    os.makedirs(pool_dir, exist_ok=True)
    pool_id = entry.get("pool_id", hashlib.md5(str(entry).encode()).hexdigest()[:12])
    filepath = os.path.join(pool_dir, f"{pool_id}.json")
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(entry, f, ensure_ascii=False, indent=2)


def load_source_pool(BASE_DIR: str) -> List[Dict]:
    """加载全部资料池"""
    pool_dir = os.path.join(BASE_DIR, "data", "source_pool")
    if not os.path.exists(pool_dir):
        return []
    records = []
    for fname in os.listdir(pool_dir):
        if fname.endswith(".json"):
            try:
                with open(os.path.join(pool_dir, fname), 'r', encoding='utf-8') as f:
                    records.append(json.load(f))
            except Exception:
                pass
    return records


def query_pool(pool: List[Dict], keywords: List[str], min_quality: int = 50) -> List[Dict]:
    """从资料池中按关键词搜索高质量附件"""
    matches = []
    for entry in pool:
        if entry.get("is_weak"):
            continue
        if entry.get("quality_score", 0) < min_quality:
            continue
        text = f"{entry.get('title','')} {' '.join(entry.get('main_topics',[]))} {' '.join(entry.get('usable_for',[]))}"
        score = sum(1 for kw in keywords if kw.lower() in text.lower())
        if score >= 1:
            entry["_match_score"] = score
            matches.append(entry)
    matches.sort(key=lambda x: x.get("_match_score", 0) + x.get("quality_score", 0) / 100, reverse=True)
    return matches
