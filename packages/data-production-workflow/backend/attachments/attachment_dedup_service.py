"""
v3.3 附件去重服务 — 三层去重：SHA256 hash / 改名重复 / 高度相似
"""
import hashlib
import json
import os
from typing import Dict, List, Tuple


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def compute_content_hash(file_path: str) -> str:
    """SHA256 文件哈希"""
    try:
        sha = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha.update(chunk)
        return sha.hexdigest()
    except Exception:
        return ""


def compute_simhash(text: str) -> str:
    """简化的 SimHash — 取文本前1000字的sha256"""
    if not text:
        return ""
    return hashlib.sha256(text[:1000].encode()).hexdigest()[:16]


def check_duplicate(
    card: Dict,
    history: List[Dict],
    thresholds: Dict = None,
) -> Tuple[str, float]:
    """
    三层去重检测。
    返回 (status, confidence):
      status = "hard_duplicate" | "possible_duplicate" | "clean"
    """
    if thresholds is None:
        thresholds = {"hard_duplicate": 0.92, "possible_duplicate": 0.82}

    content_hash = card.get("content_hash", "")
    simhash_val = card.get("simhash", "")
    title = card.get("title", "")

    if not history:
        return "clean", 0.0

    max_similarity = 0.0

    for prev in history:
        # 第一层：SHA256完全一致 → 硬重复
        if content_hash and prev.get("content_hash") == content_hash:
            return "hard_duplicate", 1.0

        # 第二层：SimHash相似度
        prev_simhash = prev.get("simhash", "")
        if simhash_val and prev_simhash:
            sim = _simhash_similarity(simhash_val, prev_simhash)
            max_similarity = max(max_similarity, sim)

        # 第三层：标题+章节相似
        prev_title = prev.get("title", "")
        if title and prev_title:
            title_sim = _jaccard_similarity(title, prev_title)
            max_similarity = max(max_similarity, title_sim)

    if max_similarity >= thresholds.get("hard_duplicate", 0.92):
        return "hard_duplicate", max_similarity
    elif max_similarity >= thresholds.get("possible_duplicate", 0.82):
        return "possible_duplicate", max_similarity

    return "clean", max_similarity


def _simhash_similarity(h1: str, h2: str) -> float:
    """SimHash相似度 — 基于hex字符匹配"""
    if not h1 or not h2:
        return 0.0
    matches = sum(1 for a, b in zip(h1, h2) if a == b)
    return matches / max(len(h1), len(h2))


def _jaccard_similarity(a: str, b: str) -> float:
    """Jaccard字符级相似度"""
    set_a = set(a)
    set_b = set(b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def load_attachment_history(history_path: str) -> List[Dict]:
    """从JSONL文件加载附件历史"""
    if not os.path.exists(history_path):
        return []
    records = []
    with open(history_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass
    return records


def save_attachment_history(history_path: str, record: Dict):
    """追加一条记录到JSONL"""
    os.makedirs(os.path.dirname(history_path), exist_ok=True)
    with open(history_path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')
