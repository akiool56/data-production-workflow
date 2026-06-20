"""
v3.3 L2附件守卫 — 验证附件数量、互补性和去重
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


def check_l2_attachments(
    question: Dict,
    attachment_details: List[Dict] = None,
    used_attachment_history: List[str] = None,
) -> Tuple[bool, List[str]]:
    """
    检查L2附件是否符合规则。
    返回 (passed, issues)
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    att_config = load_yaml_config(os.path.join(BASE, "config", "l2_attachment_rules.yaml"))
    rules = att_config.get("l2_attachment_rules", {})

    if attachment_details is None:
        attachment_details = []
    if used_attachment_history is None:
        used_attachment_history = []

    issues = []
    target = rules.get("target_count", {})
    min_att = target.get("min", 4)
    max_att = target.get("max", 8)

    # 1. 数量检查
    actual_count = len([a for a in attachment_details if a.get("下载状态") == "成功"])
    if actual_count < min_att:
        issues.append(f"[HARD] 附件数量不足：{actual_count}个（最少{min_att}个）")
    if actual_count > max_att:
        issues.append(f"[HARD] 附件数量超标：{actual_count}个（最多{max_att}个）")

    # 2. 去重检查
    if attachment_details and used_attachment_history:
        for att in attachment_details:
            url = att.get("来源URL", "")
            title = att.get("来源标题", "")
            content_hash = att.get("content_hash", "")

            if url and url in used_attachment_history:
                issues.append(f"[WARN] 附件URL已使用过: {title or url[:60]}")
            if content_hash and content_hash in used_attachment_history:
                issues.append(f"[WARN] 附件内容hash已使用过: {title or content_hash[:16]}")

    # 3. 弱附件检查
    for att in attachment_details:
        if att.get("is_weak"):
            issues.append(f"[HARD] 弱附件: {att.get('文件名', '')} — {att.get('not_suitable_for', '')}")
        if att.get("下载状态") != "成功":
            issues.append(f"[HARD] 附件下载失败: {att.get('文件名', '')}")

    # 4. 互补性检查
    if len(attachment_details) >= 4:
        main_topics_list = [set(a.get("main_topics", [])) for a in attachment_details]
        # 检查是否有过多重复话题
        if len(main_topics_list) >= 2:
            all_topics = main_topics_list[0].copy()
            for topics in main_topics_list[1:]:
                overlap = all_topics & topics
                if len(overlap) > len(all_topics) * 0.6:
                    issues.append("[WARN] 附件之间话题重叠度过高，可能不够互补")
                all_topics |= topics

    # 5. 各类附件检查
    has_policy = any("政策" in str(a.get("main_topics", [])) or "法规" in str(a.get("main_topics", []))
                     or "标准" in str(a.get("main_topics", [])) for a in attachment_details)
    has_data = any(a.get("文件格式", "") in ("xlsx", "csv", "json") for a in attachment_details)
    has_external = any(a.get("来源域名", "").endswith(("gov.cn", "org.cn", "edu.cn"))
                      for a in attachment_details)

    if not has_policy:
        issues.append("[WARN] 缺少政策/规则/标准类附件")
    if not has_data and len(attachment_details) >= 4:
        issues.append("[WARN] 缺少数据表格类附件（XLSX/CSV/JSON）")
    if not has_external and len(attachment_details) >= 4:
        issues.append("[WARN] 缺少可交叉验证的外部公开资料")

    hard_issues = [i for i in issues if i.startswith("[HARD]")]
    passed = len(hard_issues) == 0

    return passed, issues
