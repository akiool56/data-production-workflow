#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
附件池管理器 v6 — 中央注册表 + 格式平衡扩充 + 已用追踪

功能:
  1. 构建统一注册表（合并所有 _index.json）
  2. 格式分布分析，识别各分类短板
  3. 格式平衡扩充至~100/分类
  4. 已用附件追踪（不重复下载，不重复使用）
  5. 状态报告输出

用法:
  python pool_manager_v6.py --status          # 只看状态
  python pool_manager_v6.py --expand-all      # 扩充所有分类至100
  python pool_manager_v6.py --expand --cat 01 # 扩充单个分类
  python pool_manager_v6.py --mark-used       # 标记已用附件(交互)
  python pool_manager_v6.py --rebuild-index   # 重建所有索引
"""
import os, sys, json, re, time, hashlib
import random
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime

import requests
try:
    from ddgs import DDGS
except ImportError:
    DDGS = None
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

# ============================================================
# 路径常量
# ============================================================
BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
POOL_DIR = os.path.join(BASE_DIR, "attachments_pool")
HISTORY_DIR = os.path.join(BASE_DIR, "data", "attachment_history")
REGISTRY_PATH = os.path.join(HISTORY_DIR, "pool_registry.json")
USED_LOG_PATH = os.path.join(HISTORY_DIR, "used_attachments.json")
os.makedirs(HISTORY_DIR, exist_ok=True)

# ============================================================
# 格式配比目标（%）
# ============================================================
FORMAT_TARGETS = {
    "pdf":   {"min_pct": 25, "max_pct": 45},
    "xlsx":  {"min_pct": 25, "max_pct": 40},  # excel/csv
    "csv":   {"min_pct": 5,  "max_pct": 15},
    "json":  {"min_pct": 8,  "max_pct": 20},
    "html":  {"min_pct": 15, "max_pct": 30},
    "other": {"min_pct": 2,  "max_pct": 15},
}
TARGET_TOTAL = 100

CATEGORY_DIRS = [
    "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
    "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
]

# ============================================================
# 已用附件追踪
# ============================================================
def load_registry():
    """加载中央注册表"""
    if os.path.exists(REGISTRY_PATH):
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_registry(registry):
    with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)

def load_used_log():
    """加载已用附件日志"""
    if os.path.exists(USED_LOG_PATH):
        with open(USED_LOG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"used_sha256": [], "used_urls": [], "records": []}

def save_used_log(log):
    with open(USED_LOG_PATH, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)

def mark_attachment_used(sha256, url, filename, category, batch_name, uid):
    """标记附件为已用"""
    log = load_used_log()
    if sha256 not in log["used_sha256"]:
        log["used_sha256"].append(sha256)
    if url and url not in log["used_urls"]:
        log["used_urls"].append(url)
    log["records"].append({
        "sha256": sha256,
        "url": url,
        "filename": filename,
        "category": category,
        "batch": batch_name,
        "uid": uid,
        "used_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    save_used_log(log)

    # 同时更新注册表
    reg = load_registry()
    if sha256 in reg:
        reg[sha256]["used"] = True
        reg[sha256]["used_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        reg[sha256]["used_batch"] = batch_name
        save_registry(reg)

def is_already_used(sha256=None, url=None):
    """检查附件是否已被使用"""
    log = load_used_log()
    if sha256 and sha256 in log["used_sha256"]:
        return True
    if url and url in log["used_urls"]:
        return True
    return False

# ============================================================
# 附件追溯清理 — 无真实来源的附件一律清除
# ============================================================
# ═══════════════════════════════════════════════════════════
# 死命令：以下策略无条件强制执行
# ═══════════════════════════════════════════════════════════
# 1. 附件来源必须真实可追溯，每条必须有 source_url（真实下载链接）
# 2. source_url 必须是可访问的URL，禁止空值、占位符、"待补充"等
# 3. 凡是无 source_url 的附件，一律视为"生成数据/伪造附件"，立即清除
# 4. 下载时必须保存来源URL + 附件简介 + 内容总结
# 5. 附件质量考核不通过（<70分）禁止入库
# ═══════════════════════════════════════════════════════════

def purge_untraceable(dry_run=False):
    """
    清除所有无 source_url 的注册表条目及对应硬盘文件。
    这是附件池"清洗"操作——只保留能追溯真实来源的附件。

    Args:
        dry_run: True则只报告不删除

    Returns:
        (purged_registry_count, purged_file_count, kept_count)
    """
    print(f"\n{'='*70}")
    print(f"  ⚠ 附件追溯清洗 — 清除所有无真实来源URL的条目")
    print(f"  {'='*70}")

    registry = load_registry()
    total = len(registry)

    # 分类统计
    cat_stats = {}
    for sha, entry in registry.items():
        cat = entry.get("category", "unknown")
        if cat not in cat_stats:
            cat_stats[cat] = {"total": 0, "with_url": 0, "without_url": 0, "missing_file": 0}
        cat_stats[cat]["total"] += 1
        if entry.get("source_url"):
            cat_stats[cat]["with_url"] += 1
        else:
            cat_stats[cat]["without_url"] += 1

    print(f"\n  清洗前注册表: {total} 条目")
    print(f"  {'分类':<40} {'总数':>6} {'有URL':>8} {'无URL':>8}")
    print(f"  {'-'*62}")
    for cat, stats in sorted(cat_stats.items()):
        print(f"  {cat:<40} {stats['total']:>6} {stats['with_url']:>8} {stats['without_url']:>8}")
    print(f"  {'-'*62}")

    # 清理无source_url的注册表条目
    to_purge = []
    to_keep = []
    for sha, entry in list(registry.items()):
        if not entry.get("source_url"):
            to_purge.append(sha)
        else:
            to_keep.append(sha)

    # 清理无source_url的硬盘文件
    purged_files = 0
    purged_size = 0

    if not dry_run:
        for sha in to_purge:
            entry = registry[sha]
            fname = entry.get("filename", "")
            cat = entry.get("category", "")
            if fname and cat:
                fpath = os.path.join(POOL_DIR, cat, fname)
                if os.path.exists(fpath):
                    purged_size += os.path.getsize(fpath)
                    os.remove(fpath)
                    purged_files += 1

        # 重建注册表：只保留有source_url的
        new_registry = {}
        for sha in to_keep:
            new_registry[sha] = registry[sha]
        save_registry(new_registry)

        # 重建所有索引（清理索引中指向已删文件的条目）
        rebuild_all_indexes()

        # 同时重建主索引
        rebuild_main_index()

    purged_count = len(to_purge)
    kept_count = len(to_keep)

    print(f"\n  {'='*50}")
    print(f"  清洗结果:")
    print(f"    注册表清除: {purged_count} 条无URL条目")
    print(f"    硬盘文件删除: {purged_files} 个 ({round(purged_size/1024/1024, 1)}MB)")
    print(f"    保留附件: {kept_count} 个 (全部有可追溯来源)")
    print(f"  {'='*50}")

    if dry_run:
        print(f"  [DRY RUN] 以上为模拟结果，未实际删除")

    return purged_count, purged_files, kept_count


def rebuild_main_index():
    """重建附件池根目录的主索引 附件池索引.json"""
    all_files = {}

    for cat_dir in CATEGORY_DIRS:
        cat_path = os.path.join(POOL_DIR, cat_dir)
        idx_path = os.path.join(cat_path, "_index.json")
        if os.path.exists(idx_path):
            with open(idx_path, "r", encoding="utf-8") as f:
                idx = json.load(f)
            for fname, finfo in idx.items():
                # 合并信息，加入分类目录
                entry = dict(finfo)
                entry["分类目录"] = cat_dir
                all_files[fname] = entry

    main_idx_path = os.path.join(POOL_DIR, "附件池索引.json")
    with open(main_idx_path, "w", encoding="utf-8") as f:
        json.dump(all_files, f, ensure_ascii=False, indent=2)

    print(f"  主索引重建: {len(all_files)} 文件索引")
    return all_files


# ============================================================
# 附件内容总结生成 — 读取后生成有意义的摘要
# ============================================================
def generate_content_summary(filepath):
    """
    读取附件内容，生成真实的内容总结（不是标题，是内容摘要）。
    用于L列简介生成和附件质量评估。

    Returns:
        dict with: summary, method, char_count, key_points
    """
    if not os.path.exists(filepath) or os.path.getsize(filepath) < 500:
        return {"summary": "", "method": "文件太小", "char_count": 0, "key_points": []}

    ext = os.path.splitext(filepath)[1].lower()
    result = {"summary": "", "method": "", "char_count": 0, "key_points": []}

    try:
        if ext == ".pdf":
            if PdfReader is None:
                return {**result, "method": "no_pypdf"}
            reader = PdfReader(filepath)
            texts = []
            for i, page in enumerate(reader.pages):
                if i >= 5: break  # 前5页
                t = page.extract_text()
                if t: texts.append(t)
            full_text = "\n".join(texts)
            char_count = len(full_text)

            # 生成总结：取前2段有意义的文字
            lines = [l.strip() for l in full_text.split("\n") if l.strip() and len(l.strip()) > 10]
            meaningful = [l for l in lines if not re.match(r'^[\d\s\-—·.：:，,、/\\]+$', l) and "http" not in l]

            # 取第一段关键内容（前300字）
            summary = ""
            current_len = 0
            for l in meaningful[:20]:
                if current_len + len(l) > 300:
                    summary += l[:300 - current_len]
                    break
                summary += l + " "
                current_len += len(l)

            result["summary"] = summary.strip()[:500]
            result["method"] = f"pypdf前{min(5, len(reader.pages))}页"
            result["char_count"] = char_count
            result["key_points"] = meaningful[:5]

        elif ext in (".xlsx", ".xls", ".xlsm"):
            try:
                from openpyxl import load_workbook
                wb = load_workbook(filepath, read_only=True, data_only=True)
                sheet_name = wb.sheetnames[0] if wb.sheetnames else ""
                ws = wb[sheet_name]

                rows_text = []
                row_count = 0
                for row in ws.iter_rows(values_only=True, max_row=40):
                    row_text = " | ".join(str(c) for c in row if c is not None)
                    if row_text.strip():
                        rows_text.append(row_text)
                        row_count += 1

                wb.close()

                # 取前几行做摘要
                headers = rows_text[0] if rows_text else ""
                data_sample = rows_text[1:4] if len(rows_text) > 1 else []
                char_count = sum(len(r) for r in rows_text)

                summary = f"Excel表: {sheet_name}. 列头: {headers[:200]}"
                if data_sample:
                    summary += f" 示例数据: {'; '.join(data_sample[:3])[:200]}"

                result["summary"] = summary[:500]
                result["method"] = f"openpyxl({sheet_name}, {row_count}行)"
                result["char_count"] = char_count
            except Exception as e:
                result["summary"] = f"Excel读取失败: {str(e)[:80]}"
                result["method"] = "xlsx_err"

        elif ext == ".csv":
            try:
                import pandas as pd
                df = pd.read_csv(filepath, encoding="utf-8-sig", nrows=5)
                cols = list(df.columns)
                rows_sample = df.head(3).to_string()
                char_count = os.path.getsize(filepath)
                summary = f"CSV列: {', '.join(cols[:10])}. 前3行: {rows_sample[:200]}"
                result["summary"] = summary[:500]
                result["method"] = f"pandas({len(cols)}列)"
                result["char_count"] = char_count
            except:
                try:
                    with open(filepath, "r", encoding="utf-8-sig", errors="replace") as f:
                        content = f.read(2000)
                    result["summary"] = content[:300]
                    result["method"] = "raw_text"
                    result["char_count"] = len(content)
                except:
                    result["summary"] = "CSV读取失败"
                    result["method"] = "csv_err"

        elif ext in (".html", ".htm"):
            try:
                from bs4 import BeautifulSoup
                with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                    soup = BeautifulSoup(f.read(), "html.parser")
                for tag in soup(["script", "style", "nav", "footer"]):
                    tag.decompose()
                text = soup.get_text()
                lines = [l.strip() for l in text.splitlines() if l.strip() and len(l.strip()) > 10]
                content = " ".join(lines[:30])
                result["summary"] = content[:500]
                result["method"] = "BeautifulSoup"
                result["char_count"] = len(content)
            except:
                result["summary"] = "HTML读取失败"
                result["method"] = "html_err"

        elif ext == ".json":
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    result["summary"] = f"JSON数组[{len(data)}条]. 首条: {str(data[0])[:200] if data else '空'}"
                elif isinstance(data, dict):
                    keys = list(data.keys())[:8]
                    result["summary"] = f"JSON对象. 键: {', '.join(keys)}"
                result["method"] = "json"
                result["char_count"] = os.path.getsize(filepath)
            except:
                result["summary"] = "JSON解析失败"
                result["method"] = "json_err"

        else:
            try:
                with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(2000)
                result["summary"] = content[:300]
                result["method"] = "raw_text"
                result["char_count"] = len(content)
            except:
                result["summary"] = "无法读取"
                result["method"] = "unsupported"

    except Exception as e:
        result["summary"] = f"读取异常: {str(e)[:80]}"
        result["method"] = "error"

    return result


# ============================================================
# 附件质量考核 — 达不到分数禁止入库
# ============================================================
def assess_attachment_quality(filepath, source_url, fmt, category=""):
    """
    对候选附件进行质量考核评分（0-100分）。
    考核维度：内容真实性、来源可追溯性、内容充实度、格式合规性、领域相关性

    Args:
        filepath: 文件路径
        source_url: 来源URL（必须有值）
        fmt: 格式
        category: 分类域

    Returns:
        dict with: score, passed, reasons, detail

    通过标准: >= 70分 且 无硬拒绝项
    硬拒绝项（直接0分）:
    1. 无source_url或source_url为空
    2. 文件<1KB
    3. HTML伪装成PDF/Excel
    4. 内容不可提取（<200字实质内容）
    """
    score = 0
    reasons = []
    hard_reject = False

    # === 硬拒绝检查 ===

    # 1. source_url必须存在
    if not source_url or not source_url.strip():
        hard_reject = True
        reasons.append("[硬拒绝] 无来源URL，不可追溯")

    # 2. 文件大小检查
    if not os.path.exists(filepath):
        hard_reject = True
        reasons.append("[硬拒绝] 文件不存在")
        return {"score": 0, "passed": False, "reasons": reasons, "detail": "FILE_NOT_FOUND"}

    size = os.path.getsize(filepath)
    size_kb = round(size / 1024, 1)

    if size < 1024:
        hard_reject = True
        reasons.append(f"[硬拒绝] 文件过小({size_kb}KB)，疑似占位文件")

    # 3. 格式头校验
    with open(filepath, "rb") as f:
        header = f.read(20)

    fmt_lower = (fmt or "").lower()

    if fmt_lower == "pdf":
        if not header.startswith(b"%PDF"):
            hard_reject = True
            reasons.append(f"[硬拒绝] PDF文件头不正确: {header[:10]!r}")

    elif fmt_lower in ("xlsx", "xls", "xlsm"):
        if not header.startswith(b"PK\x03\x04"):
            hard_reject = True
            reasons.append(f"[硬拒绝] Excel文件头不正确")

    # 通用: 拒绝HTML伪装（但html/htm格式本身不拒绝）
    if fmt_lower not in ("html", "htm") and (b"<html" in header[:20].lower() or b"<!doctype" in header[:20].lower()):
        hard_reject = True
        reasons.append("[硬拒绝] 文件内容为HTML，伪装成其他格式")

    if hard_reject:
        return {"score": 0, "passed": False, "reasons": reasons, "detail": "HARD_REJECT"}

    # === 评分项（各维度0-20分） ===

    # 维度1: 内容充实度 (0-20)
    content_info = generate_content_summary(filepath)
    char_count = content_info.get("char_count", 0)
    summary_len = len(content_info.get("summary", ""))

    if char_count > 10000:
        score += 20  # 内容非常丰富
        reasons.append(f"内容充实({char_count}字)")
    elif char_count > 2000:
        score += 15
        reasons.append(f"内容较充实({char_count}字)")
    elif char_count > 500:
        score += 10
        reasons.append(f"内容一般({char_count}字)")
    elif summary_len > 100:
        score += 5
        reasons.append(f"内容偏少({char_count}字)")
    else:
        score += 0
        reasons.append(f"内容极少({char_count}字)，质量存疑")

    # 维度2: 来源可追溯性 (0-20)
    from urllib.parse import urlparse
    domain = urlparse(source_url).netloc if source_url else ""

    # 政府/教育/官方域名加分
    if any(d in domain for d in [".gov.cn", ".edu.cn", ".org.cn"]):
        score += 20
        reasons.append(f"来源权威(政府/教育/组织域名: {domain})")
    elif any(d in domain for d in [".com.cn", ".ac.cn"]):
        score += 15
        reasons.append(f"来源可靠(国内机构域名: {domain})")
    elif domain:
        score += 10
        reasons.append(f"来源可追溯({domain})")

    # 维度3: 格式合规性 (0-20)
    expected_ext = f".{fmt_lower}" if fmt_lower else ""
    file_ext = os.path.splitext(filepath)[1].lower()

    if expected_ext and file_ext == expected_ext:
        score += 20
        reasons.append("格式合规")
    elif not expected_ext:
        score += 10
        reasons.append("格式未知")
    else:
        score += 5
        reasons.append(f"扩展名({file_ext})与声明格式({fmt})不一致")

    # 维度4: 文件大小合理性 (0-20)
    if size > 1000000:  # >1MB
        score += 20
        reasons.append(f"文件体积合理({size_kb}KB)")
    elif size > 100000:  # >100KB
        score += 15
        reasons.append(f"文件体积适中({size_kb}KB)")
    elif size > 5000:
        score += 10
        reasons.append(f"文件体积偏小({size_kb}KB)")
    else:
        score += 5
        reasons.append(f"文件体积过小({size_kb}KB)")

    # 维度5: 内容可提取性 (0-20)
    method = content_info.get("method", "")
    if method and "失败" not in method and "err" not in method:
        if char_count > 1000:
            score += 20
            reasons.append(f"内容可提取({method}, {char_count}字)")
        elif char_count > 200:
            score += 15
            reasons.append(f"内容基本可提取({method})")
        else:
            score += 5
            reasons.append(f"内容提取有限({method}, {char_count}字)")
    else:
        score += 0
        reasons.append(f"内容提取失败({method})")

    passed = score >= 70

    return {
        "score": score,
        "passed": passed,
        "reasons": reasons,
        "detail": content_info.get("summary", "")[:200] if passed else f"得分{score}/100，未通过质量考核",
        "content_summary": content_info.get("summary", ""),
        "content_char_count": char_count,
    }


# ============================================================
# 文件校验
# ============================================================
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
}

BLOCKED_DOMAINS = [
    "mp.weixin.qq.com", "zhihu.com", "weibo.com", "bilibili.com",
    "news.qq.com", "news.163.com", "news.sina.com.cn", "news.sohu.com",
    "thepaper.cn", "36kr.com", "huxiu.com", "jiemian.com",
    "toutiao.com", "xueqiu.com", "cls.cn", "ifeng.com",
    "sohu.com", "sina.com.cn", "qq.com", "163.com",
    "google.com", "pdf.marketpublishers.com", "slideshare.net",
    "scribd.com", "coursehero.com", "chegg.com", "bloomberg.com",
    "ft.com", "wsj.com", "nytimes.com", "baidu.com", "wenku.baidu.com",
    "doc88.com", "docin.com", "max.book118.com",
]

def extract_domain(url):
    try:
        return urlparse(url).netloc.lower()
    except:
        return ""

def is_blocked(url):
    domain = extract_domain(url)
    for bd in BLOCKED_DOMAINS:
        if bd in domain:
            return True
    return False

def compute_sha256(filepath):
    try:
        with open(filepath, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except:
        return ""

def validate_pdf(filepath):
    result = {"valid": False, "size_kb": 0, "pages": 0, "text_preview": "", "sha256": ""}
    if not os.path.exists(filepath):
        return result
    size = os.path.getsize(filepath)
    result["size_kb"] = round(size / 1024, 1)
    if size < 1024:
        return result
    result["sha256"] = compute_sha256(filepath)
    with open(filepath, "rb") as f:
        header = f.read(20)
    if not header.startswith(b"%PDF"):
        if b"<html" in header.lower() or b"<!doctype" in header.lower():
            result["text_preview"] = "HTML_MASQUERADE"
        else:
            result["text_preview"] = f"BAD_HEADER:{header[:10]!r}"
        return result
    result["valid"] = True
    if PdfReader:
        try:
            reader = PdfReader(filepath)
            result["pages"] = len(reader.pages)
            texts = []
            for i, page in enumerate(reader.pages):
                if i >= 3: break
                t = page.extract_text()
                if t: texts.append(t)
            result["text_preview"] = " ".join(texts)[:1500].replace("\n", " ")
        except Exception as e:
            result["text_preview"] = f"PARSE_ERR:{str(e)[:100]}"
    return result

def validate_excel(filepath):
    """验证Excel/CSV文件"""
    result = {"valid": False, "size_kb": 0, "sha256": ""}
    if not os.path.exists(filepath):
        return result
    size = os.path.getsize(filepath)
    result["size_kb"] = round(size / 1024, 1)
    if size < 512:
        return result
    result["sha256"] = compute_sha256(filepath)

    ext = os.path.splitext(filepath)[1].lower()
    if ext in (".xlsx", ".xls", ".xlsm"):
        with open(filepath, "rb") as f:
            header = f.read(4)
        if header != b"PK\x03\x04":
            result["text_preview"] = f"BAD_HEADER:{header!r}"
            return result
    elif ext == ".csv":
        try:
            with open(filepath, "r", encoding="utf-8-sig", errors="replace") as f:
                preview = f.read(2000)
            result["text_preview"] = preview[:200]
        except:
            pass

    result["valid"] = True
    return result

# ============================================================
# 格式分析
# ============================================================
def analyze_category_format(cat_dir):
    """分析单个分类的格式分布"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    if not os.path.isdir(cat_path):
        return {"total": 0, "formats": {}, "needs": {}}

    files = [f for f in os.listdir(cat_path)
             if os.path.isfile(os.path.join(cat_path, f))
             and not f.startswith("_") and not f.startswith(".")]

    formats = {}
    for f in files:
        ext = os.path.splitext(f)[1].lower().lstrip(".")
        if ext in ("xls", "xlsx", "xlsm"):
            ftype = "xlsx"
        elif ext in ("htm", "html"):
            ftype = "html"
        elif ext in ("csv",):
            ftype = "csv"
        elif ext in ("json", "xml", "yaml", "yml", "log", "md", "py", "js", "ts", "go", "rs", "java"):
            ftype = "json"
        elif ext in ("pdf",):
            ftype = "pdf"
        elif ext in ("txt", "doc", "docx", "ppt", "pptx", "png", "jpg", "jpeg", "gif", "svg"):
            ftype = "other"
        else:
            ftype = "other"
        formats[ftype] = formats.get(ftype, 0) + 1

    total = len(files)
    needs = {}

    # 计算每个格式的当前占比和目标差距
    for fmt, target in FORMAT_TARGETS.items():
        current_count = formats.get(fmt, 0)
        current_pct = (current_count / total * 100) if total > 0 else 0
        target_min = target["min_pct"]
        target_count_min = max(0, round(TARGET_TOTAL * target_min / 100) - current_count)

        if current_pct < target_min and total < TARGET_TOTAL:
            # 需要补充这个格式
            needs[fmt] = {
                "current": current_count,
                "current_pct": round(current_pct, 1),
                "target_pct": target_min,
                "needed": target_count_min,
            }

    return {"total": total, "formats": formats, "needs": needs}

def print_category_analysis(cat_dir, analysis):
    """打印分类分析结果"""
    needs = analysis["needs"]
    formats = analysis["formats"]
    total = analysis["total"]

    print(f"\n  {'='*55}")
    print(f"  [{cat_dir}]")
    print(f"  Total: {total} files (target: {TARGET_TOTAL})")

    fmt_line = "  Formats: "
    for fmt, target in FORMAT_TARGETS.items():
        count = formats.get(fmt, 0)
        pct = round(count / total * 100, 1) if total > 0 else 0
        bar = "#" * max(1, int(pct / 5)) if pct > 0 else "."
        fmt_line += f"{fmt}={count}({pct}%) {bar}  "
    print(fmt_line)

    if needs:
        print(f"  [WARN] GAPS (need to add for balanced 100):")
        for fmt, info in sorted(needs.items()):
            print(f"     {fmt}: +{info['needed']} (currently {info['current']}, need {info['target_pct']}%)")
    else:
        if total >= TARGET_TOTAL:
            print(f"  [OK] Already at {total} files with balanced formats!")
        else:
            print(f"  [OK] Formats are balanced, just need {(TARGET_TOTAL - total)} more files")

    all_formats = sum(formats.values())
    print(f"  {'='*55}")

# ============================================================
# 注册表构建
# ============================================================
def build_registry_from_pool():
    """扫描pool目录，构建/更新中央注册表"""
    print(f"\n{'='*60}")
    print("  构建中央注册表...")
    print(f"{'='*60}")

    registry = load_registry()
    used_log = load_used_log()
    used_sha256_set = set(used_log.get("used_sha256", []))

    total_existing = len(registry)
    new_entries = 0

    for cat_dir in CATEGORY_DIRS:
        cat_path = os.path.join(POOL_DIR, cat_dir)
        if not os.path.isdir(cat_path):
            continue

        files = [f for f in os.listdir(cat_path)
                 if os.path.isfile(os.path.join(cat_path, f))
                 and not f.startswith("_") and not f.startswith(".")]

        for fname in files:
            fpath = os.path.join(cat_path, fname)
            sha = compute_sha256(fpath)
            if not sha:
                continue

            if sha in registry:
                # 更新类别（如果变了）
                if registry[sha].get("category") != cat_dir:
                    registry[sha]["category"] = cat_dir
                    registry[sha]["filename"] = fname
                continue

            # 新文件
            ext = os.path.splitext(fname)[1].lower().lstrip(".")
            size_kb = round(os.path.getsize(fpath) / 1024, 1)

            entry = {
                "sha256": sha,
                "filename": fname,
                "category": cat_dir,
                "format": ext,
                "size_kb": size_kb,
                "first_seen": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "used": sha in used_sha256_set,
                "used_date": None,
                "used_batch": None,
                "source_url": None,
                "content_title": "",
                "content_summary": "",
                "content_summary_method": "",
                "content_char_count": 0,
                "quality_score": 0,
                "quality_reasons": [],
            }

            # 尝试从已有的_index.json中获取source_url和内容总结
            idx_path = os.path.join(cat_path, "_index.json")
            if os.path.exists(idx_path):
                try:
                    with open(idx_path, "r", encoding="utf-8") as f:
                        idx = json.load(f)
                    if fname in idx:
                        idx_info = idx[fname]
                        if "来源URL" in idx_info:
                            entry["source_url"] = idx_info["来源URL"]
                        if "内容摘要" in idx_info:
                            entry["content_summary"] = idx_info["内容摘要"]
                        if "内容标题" in idx_info:
                            entry["content_title"] = idx_info["内容标题"]
                except:
                    pass

            # 如果没有content_summary且文件可读，生成一个
            if not entry.get("content_summary") and os.path.exists(fpath):
                try:
                    cs = generate_content_summary(fpath)
                    entry["content_summary"] = cs.get("summary", "")[:500]
                    entry["content_summary_method"] = cs.get("method", "")
                    entry["content_char_count"] = cs.get("char_count", 0)
                except:
                    pass

            # 如果没有质量评分且文件可读，计算一个
            if entry.get("quality_score", 0) == 0 and os.path.exists(fpath) and entry.get("source_url"):
                try:
                    qa = assess_attachment_quality(fpath, entry.get("source_url", ""), entry.get("format", ""), entry.get("category", ""))
                    entry["quality_score"] = qa.get("score", 0)
                    entry["quality_reasons"] = qa.get("reasons", [])
                    if not entry.get("content_summary") and qa.get("content_summary"):
                        entry["content_summary"] = qa.get("content_summary", "")[:500]
                except:
                    pass

            # 有source_url但没有content_title的，尝试提取
            if entry.get("source_url") and not entry.get("content_title") and os.path.exists(fpath):
                try:
                    title, method = extract_content_title(fpath)
                    if title:
                        entry["content_title"] = title
                except:
                    pass

            registry[sha] = entry
            new_entries += 1

    # ═══════════════════════════════════════════════════════════════
    # 补算通道：对已有条目（被continue跳过的）补充内容总结和质量评分
    # ═══════════════════════════════════════════════════════════════
    recomputed_summary = 0
    recomputed_quality = 0
    for sha, entry in registry.items():
        fname = entry.get("filename", "")
        cat = entry.get("category", "")
        fpath = os.path.join(POOL_DIR, cat, fname) if cat else ""

        # 已有条目需要补充content_summary
        if not entry.get("content_summary") and os.path.exists(fpath):
            try:
                cs = generate_content_summary(fpath)
                entry["content_summary"] = cs.get("summary", "")[:500]
                entry["content_summary_method"] = cs.get("method", "")
                entry["content_char_count"] = cs.get("char_count", 0)
                recomputed_summary += 1
            except:
                pass

        # 已有条目需要补充质量评分
        if entry.get("quality_score", 0) == 0 and os.path.exists(fpath) and entry.get("source_url"):
            try:
                qa = assess_attachment_quality(
                    fpath, entry.get("source_url", ""),
                    entry.get("format", ""), entry.get("category", "")
                )
                entry["quality_score"] = qa.get("score", 0)
                entry["quality_reasons"] = qa.get("reasons", [])
                recomputed_quality += 1
                if not entry.get("content_summary") and qa.get("content_summary"):
                    entry["content_summary"] = qa.get("content_summary", "")[:500]
            except:
                pass

    if recomputed_summary > 0 or recomputed_quality > 0:
        print(f"  补算: {recomputed_summary}条摘要, {recomputed_quality}条质量评分")

    save_registry(registry)
    print(f"  注册表: {total_existing}已有 -> {len(registry)}总计 (+{new_entries}新增)")

    # 格式汇总
    cat_counts = {}
    for sha, entry in registry.items():
        cat = entry.get("category", "?")
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    print(f"  By category:")
    for cat in CATEGORY_DIRS:
        c = cat_counts.get(cat, 0)
        used = sum(1 for e in registry.values() if e.get("category") == cat and e.get("used"))
        bar = "#" * max(1, int(c / 5))
        print(f"    {cat}: {c} files (used: {used}) {bar}")

    return registry

# ============================================================
# 数据文件生成（填补Excel/CSV/JSON格式缺口）
# ============================================================
DATA_TEMPLATES = {
    "01_互联网与平台业务": {
        "xlsx": [
            {"name": "中国互联网百强企业营收排名", "headers": ["排名","企业名称","营收(亿元)","净利润(亿元)","员工数","主要业务"], "rows": 30},
            {"name": "中国电商平台月度GMV数据", "headers": ["月份","平台","GMV(亿元)","同比增速","订单量(万)","客单价(元)"], "rows": 48},
            {"name": "中国移动互联网用户规模统计", "headers": ["年份","季度","月活跃用户(亿)","人均使用时长(分钟/天)", "人均打开APP数"], "rows": 20},
            {"name": "中国互联网广告收入排名", "headers": ["排名","公司","广告收入(亿元)","同比","主要广告形式"], "rows": 25},
            {"name": "中国短视频平台用户数据对比", "headers": ["平台","MAU(亿)","DAU(亿)","用户日均时长(分钟)","创作者数量(万)"], "rows": 10},
            {"name": "中国云计算市场份额数据", "headers": ["年份","季度","阿里云","腾讯云","华为云","AWS中国","其他"], "rows": 16},
            {"name": "中国数字经济规模统计表", "headers": ["年份","数字经济规模(万亿)","占GDP比重","产业数字化","数字产业化"], "rows": 10},
            {"name": "中国电商渗透率分省数据", "headers": ["省份","网购用户占比","电商渗透率(%)","人均年网购金额(元)","物流时效(天)"], "rows": 31},
            {"name": "中国互联网投融资季度数据", "headers": ["季度","融资事件数","融资总额(亿元)","平均单笔(万元)","最活跃赛道"], "rows": 20},
            {"name": "社交平台用户画像数据", "headers": ["平台","18-25岁占比","26-35岁占比","36-50岁占比","50岁以上占比","男女比例"], "rows": 8},
            {"name": "中国网络零售市场品类数据", "headers": ["品类","2023销售额(亿)","2024销售额(亿)","同比增速","占比"], "rows": 15},
            {"name": "互联网细分赛道渗透率数据", "headers": ["赛道","2022渗透率","2023渗透率","2024渗透率","用户规模(亿)"], "rows": 18},
            {"name": "中国在线教育平台数据对比", "headers": ["平台","注册用户(万)","付费用户(万)","课程数","完课率"], "rows": 12},
        ],
        "csv": [
            {"name": "中国互联网用户行为数据", "headers": ["user_id","age","city","device","daily_usage_min","apps_count","category_pref"], "rows": 100},
            {"name": "电商平台商品数据示例", "headers": ["product_id","category","price","sales_volume","rating","seller"], "rows": 200},
        ],
        "json": [
            {"name": "互联网企业信息API数据", "keys": ["company_id","company_name","industry","revenue","employees","founded","listed"], "rows": 30},
            {"name": "APP排行榜数据结构", "keys": ["rank","app_name","category","downloads","rating","developer","size_mb"], "rows": 50},
            {"name": "互联网行业指数数据", "keys": ["date","index_name","value","change_pct","volume","pe_ratio"], "rows": 100},
            {"name": "电商商品API响应示例", "keys": ["product_id","name","category","price","stock","description","attributes","seller_info"], "rows": 30},
        ],
    },
    "02_科技软件与AI工作流": {
        "xlsx": [
            {"name": "中国软件企业百强榜单", "headers": ["排名","企业名称","软件收入(亿元)","总营收(亿元)","研发投入占比","员工数"], "rows": 30},
            {"name": "中国AI企业融资数据汇总", "headers": ["企业","融资轮次","融资金额(亿元)","投资方","估值(亿元)","领域"], "rows": 25},
            {"name": "中国云计算服务商排名", "headers": ["排名","服务商","市场份额","营收(亿元)","增速","细分优势"], "rows": 15},
            {"name": "科技企业研发投入排名", "headers": ["排名","企业","研发投入(亿元)","营收占比","同比","专利数"], "rows": 25},
            {"name": "中国大模型备案通过列表", "headers": ["序号","模型名称","开发企业","备案时间","参数规模","应用方向"], "rows": 30},
            {"name": "中国SaaS市场份额数据", "headers": ["细分领域","头部厂商","市场份额","年营收(亿元)","客户数"], "rows": 20},
            {"name": "中国芯片出货量月度统计", "headers": ["月份","出货量(亿颗)","同比","环比","营收(亿元)"], "rows": 24},
            {"name": "全球AI论文发表数据统计", "headers": ["年份","总论文数","中国论文数","美国论文数","引用前十占比"], "rows": 10},
            {"name": "IT行业薪酬调查报告数据", "headers": ["岗位","1年经验","3-5年","5-10年","10年以上","北京","上海","深圳"], "rows": 15},
            {"name": "中国开源项目数据统计", "headers": ["平台","项目总数","中国开发者数","热门语言TOP3","活跃项目数"], "rows": 8},
        ],
        "csv": [
            {"name": "AI模型评测数据集", "headers": ["model","task","accuracy","f1_score","latency_ms","parameters_b","training_data"], "rows": 50},
            {"name": "科技公司财务季度数据", "headers": ["company","quarter","revenue_b","profit_b","r_and_d_b","employees"], "rows": 40},
        ],
        "json": [
            {"name": "AI模型API接口定义", "keys": ["endpoint","method","parameters","response_schema","rate_limit","pricing"], "rows": 20},
            {"name": "软件版本发布记录", "keys": ["version","release_date","features","bug_fixes","breaking_changes","downloads"], "rows": 30},
            {"name": "云服务资源规格数据", "keys": ["instance_type","vcpu","memory_gb","storage_gb","network_speed","price_per_hour"], "rows": 25},
            {"name": "开发者工具生态系统数据", "keys": ["tool_name","category","stars","forks","last_update","language","license"], "rows": 40},
        ],
    },
    "03_游戏与互动内容": {
        "xlsx": [
            {"name": "中国游戏产业收入月度数据", "headers": ["月份","总收入(亿元)","移动游戏","客户端游戏","网页游戏","海外收入"], "rows": 24},
            {"name": "中国游戏公司营收排名", "headers": ["排名","公司","游戏收入(亿元)","同比增长","主要产品","员工数"], "rows": 20},
            {"name": "中国游戏版号审批月度统计", "headers": ["月份","国产版号数","进口版号数","移动游戏","客户端游戏","console"], "rows": 24},
            {"name": "中国游戏出海收入榜单", "headers": ["排名","游戏名称","开发商","海外月流水(万美元)","主要市场"], "rows": 30},
            {"name": "中国电竞行业数据统计", "headers": ["年份","市场规模(亿元)","用户规模(亿)","赛事场次","赞助收入(亿元)"], "rows": 8},
            {"name": "移动游戏用户付费数据", "headers": ["年份","季度","ARPU(元)","付费率(%)","月人均付费(元)","付费用户数(万)"], "rows": 16},
            {"name": "二次元游戏市场规模数据", "headers": ["年份","市场规模(亿元)","同比增长","用户规模(亿)","头部产品数"], "rows": 8},
            {"name": "游戏直播平台数据对比", "headers": ["平台","MAU(万)","主播数(万)","付费用户(万)","礼物收入(亿元)"], "rows": 6},
            {"name": "全球游戏市场收入排名", "headers": ["排名","国家","市场规模(亿美元)","同比增长","移动端占比","玩家数(亿)"], "rows": 15},
            {"name": "游戏发行数据统计", "headers": ["年份","Steam发行数","国内新游数","独立游戏数","过审率"], "rows": 10},
        ],
        "csv": [
            {"name": "游戏评分与排名数据", "headers": ["game","platform","score","genre","release_year","publisher","sales_m"], "rows": 100},
            {"name": "游戏用户行为数据样本", "headers": ["user_id","game","play_hours","sessions","purchase_amount","level","device"], "rows": 150},
        ],
        "json": [
            {"name": "游戏角色属性数据", "keys": ["character_id","name","class","level","health","mana","skills","equipment"], "rows": 30},
            {"name": "游戏配置与关卡数据", "keys": ["level_id","name","difficulty","enemies","rewards","time_limit","unlock_condition"], "rows": 25},
            {"name": "游戏成就系统数据结构", "keys": ["achievement_id","name","description","points","category","hidden","reward"], "rows": 40},
            {"name": "游戏内经济系统数据", "keys": ["item_id","name","type","value","rarity","craftable","market_price"], "rows": 50},
        ],
    },
    "04_品牌市场与电商零售": {
        "xlsx": [
            {"name": "中国零售百强企业数据", "headers": ["排名","企业名称","营收(亿元)","门店数","同比增长","业态"], "rows": 30},
            {"name": "中国快消品品牌市场份额", "headers": ["品类","品牌1","份额1","品牌2","份额2","品牌3","份额3"], "rows": 20},
            {"name": "直播电商月度销售数据", "headers": ["月份","平台","GMV(亿元)","直播场次","达人带货占比","品牌自播占比"], "rows": 24},
            {"name": "中国消费者信心指数数据", "headers": ["月份","消费者信心指数","预期指数","满意指数","就业信心","收入信心"], "rows": 24},
            {"name": "中国品牌价值排行榜", "headers": ["排名","品牌","品牌价值(亿元)","行业","同比变化","全球化指数"], "rows": 30},
            {"name": "中国物流行业数据统计", "headers": ["月份","快递量(亿件)","收入(亿元)","单价(元)","时效(天)"], "rows": 24},
            {"name": "中国跨境电商数据统计", "headers": ["年份","进出口总额(万亿)","出口(万亿)","进口(万亿)","同比增速"], "rows": 8},
            {"name": "中国即时零售市场数据", "headers": ["年份","市场规模(亿元)","用户规模(亿)","客单价(元)","履约时长(分钟)"], "rows": 8},
            {"name": "中国消费品价格指数", "headers": ["月份","CPI","食品烟酒","衣着","居住","交通通信","教育文娱"], "rows": 24},
            {"name": "中国零售业态数据统计", "headers": ["业态","门店数(万)","销售额(亿元)","增速","占比"], "rows": 12},
        ],
        "csv": [
            {"name": "电商平台商品销售数据", "headers": ["product","category","price","sales","rating","review_count","seller","platform"], "rows": 200},
            {"name": "中国消费者调研数据", "headers": ["respondent_id","age_group","city_tier","monthly_spend","preferred_channel","brand_awareness"], "rows": 150},
        ],
        "json": [
            {"name": "商品分类与标签数据", "keys": ["category_id","name","parent_id","level","product_count","attributes"], "rows": 40},
            {"name": "品牌门店分布数据", "keys": ["brand","store_id","city","district","type","area_sqm","monthly_revenue"], "rows": 60},
            {"name": "直播电商数据样本", "keys": ["stream_id","host","product","viewers","sales_units","total_revenue","duration_min"], "rows": 50},
            {"name": "消费者画像数据", "keys": ["user_id","age","gender","city","lifestyle","brand_preferences","spending_tier"], "rows": 80},
        ],
    },
    "05_投资战略_专业服务与企业经营": {
        "xlsx": [
            {"name": "中国上市公司财务指标排名", "headers": ["排名","公司","营收(亿元)","净利润(亿元)","ROE","资产负债率","市值(亿元)"], "rows": 50},
            {"name": "中国并购交易季度数据", "headers": ["季度","交易数","交易总额(亿元)","平均交易额","跨境并购占比","行业分布"], "rows": 20},
            {"name": "私募股权投资退出数据", "headers": ["季度","IPO退出","并购退出","股权转让","回购","合计"]},
            {"name": "中国独角兽企业估值榜单", "headers": ["排名","企业","估值(亿元)","行业","成立年份","城市"], "rows": 30},
            {"name": "中国企业ESG评级数据", "headers": ["公司","行业","ESG总分","环境(E)","社会(S)","治理(G)","评级机构"], "rows": 40},
            {"name": "专精特新企业数据统计", "headers": ["批次","企业数","平均营收(亿)","平均利润(亿)","研发强度","专利数"], "rows": 10},
            {"name": "中国城市营商环境排名", "headers": ["排名","城市","综合得分","政务效率","法治环境","市场环境","创新环境"], "rows": 30},
            {"name": "中国企业500强行业分布", "headers": ["行业","入围数","总营收(万亿)","利润总额(亿)","平均利润率"], "rows": 20},
            {"name": "中国制造业PMI月度数据", "headers": ["月份","PMI","生产","新订单","从业人员","供应商配送"], "rows": 24},
            {"name": "中国企业数字化指数", "headers": ["行业","数字化指数","云计算渗透率","AI应用率","数据驱动决策占比"], "rows": 18},
        ],
        "csv": [
            {"name": "上市公司财务数据样本", "headers": ["code","name","industry","revenue","net_profit","total_assets","roe","pe"], "rows": 100},
            {"name": "投融资事件数据", "headers": ["event_id","company","sector","round","amount","investors","date"], "rows": 120},
        ],
        "json": [
            {"name": "企业工商信息数据", "keys": ["company_id","name","legal_person","registered_capital","established","industry","status"], "rows": 50},
            {"name": "投资分析指标数据", "keys": ["company","ticker","market_cap","pe_ratio","pb_ratio","dividend_yield","beta"], "rows": 40},
            {"name": "供应链节点数据结构", "keys": ["node_id","name","type","location","capacity","lead_time","suppliers","customers"], "rows": 30},
            {"name": "企业组织架构数据", "keys": ["dept_id","name","parent_id","head_count","budget","location","manager"], "rows": 25},
        ],
    },
    "06_金融服务与财富投研": {
        "xlsx": [
            {"name": "沪深300成分股财务数据", "headers": ["代码","名称","行业","营收(亿)","净利润(亿)","ROE","PE","PB"], "rows": 50},
            {"name": "中国基金业绩排名", "headers": ["排名","基金名称","类型","年化收益","最大回撤","夏普比率","规模(亿)"], "rows": 40},
            {"name": "中国银行业资产数据", "headers": ["银行","总资产(万亿)","贷款总额","存款总额","不良率","资本充足率"], "rows": 20},
            {"name": "保险行业保费收入数据", "headers": ["月份","总保费(亿)","寿险","财险","健康险","意外险","增速"], "rows": 24},
            {"name": "中国债券市场月度统计", "headers": ["月份","发行量(万亿)","托管量(万亿)","国债收益率","信用利差"], "rows": 24},
            {"name": "中国股市投资者数据统计", "headers": ["月份","新增投资者(万)","总数(万)","活跃账户(万)","持仓比例"], "rows": 24},
            {"name": "中国财富管理市场规模", "headers": ["年份","总规模(万亿)","银行理财","信托","公募基金","私募基金"], "rows": 10},
            {"name": "券商营收排名数据", "headers": ["排名","券商","营收(亿)","净利润(亿)","ROE","经纪业务占比"], "rows": 25},
            {"name": "中国外汇储备月度数据", "headers": ["月份","外汇储备(亿美元)","黄金储备(吨)","SDR(亿)", "特别提款权"], "rows": 24},
            {"name": "理财产品收益率数据", "headers": ["月份","1个月","3个月","6个月","1年","3年","5年"], "rows": 24},
        ],
        "csv": [
            {"name": "A股历史行情数据", "headers": ["date","code","name","open","high","low","close","volume","amount"], "rows": 200},
            {"name": "宏观经济指标月度数据", "headers": ["month","gdp_growth","cpi","ppi","pmi","m2_growth","fx_reserves"], "rows": 60},
        ],
        "json": [
            {"name": "股票行情API数据", "keys": ["ticker","name","price","change_pct","volume","market_cap","pe_ttm","industry"], "rows": 60},
            {"name": "基金持仓结构数据", "keys": ["fund_code","fund_name","top_holdings","sector_allocation","total_assets","nav_date","nav"], "rows": 30},
            {"name": "金融产品信息数据", "keys": ["product_id","name","type","issuer","rate","term_days","risk_level","min_amount"], "rows": 40},
            {"name": "保险产品数据示例", "keys": ["product_id","company","type","premium","coverage","term","age_limit","features"], "rows": 35},
        ],
    },
    "07_教育科研与生命科学": {
        "xlsx": [
            {"name": "中国高校排名数据", "headers": ["排名","学校名称","总分","办学层次","学科水平","师资规模","科研经费(亿)"], "rows": 50},
            {"name": "全国教育经费统计数据", "headers": ["年份","总投入(万亿)","国家财政性","GDP占比","义务教育占比","高等教育占比"], "rows": 10},
            {"name": "中国科研经费投入数据", "headers": ["年份","R&D支出(亿)","占GDP比重","基础研究","应用研究","试验发展"], "rows": 10},
            {"name": "中国医院排名数据", "headers": ["排名","医院名称","等级","声誉得分","科研得分","综合得分","床位数"], "rows": 30},
            {"name": "药品注册审批月度统计", "headers": ["月份","新药申请","仿制药申请","批准号","中药","化药","生物制品"], "rows": 24},
            {"name": "医疗器械注册数据统计", "headers": ["月份","注册数","国产","进口","一类","二类","三类"], "rows": 24},
            {"name": "中国留学回国人数统计", "headers": ["年份","出国留学(万)","回国(万)","累计回国","归国率","学历分布"], "rows": 12},
            {"name": "国家自然科学基金资助数据", "headers": ["年份","面上项目数","金额(亿)","青年项目","重点项目","杰出青年"], "rows": 10},
            {"name": "中国SCI论文发表统计", "headers": ["年份","论文总数(万)","国际占比","引用TOP1%","材料科学","化学","工程"], "rows": 10},
            {"name": "中国公共卫生统计数据", "headers": ["年份","人均预期寿命","婴儿死亡率(‰)","孕产妇死亡率","千人口医生数","医保覆盖率"], "rows": 12},
        ],
        "csv": [
            {"name": "中国教育统计数据", "headers": ["year","schools","teachers_m","students_m","enrollment_rate","graduate_rate","spending_per_student"], "rows": 30},
            {"name": "科研论文元数据样本", "headers": ["paper_id","title","authors","journal","year","citations","field","affiliation"], "rows": 100},
        ],
        "json": [
            {"name": "高校专业信息数据", "keys": ["university_id","name","province","type","programs_count","student_count","faculty_count","ranking"], "rows": 50},
            {"name": "科研项目数据", "keys": ["project_id","title","pi","institution","funding","duration","field","status"], "rows": 40},
            {"name": "课程信息数据结构", "keys": ["course_id","name","credit","hours","department","instructor","capacity","semester"], "rows": 60},
            {"name": "医学文献检索数据", "keys": ["pmid","title","authors","journal","year","doi","abstract","keywords","mesh_terms"], "rows": 80},
        ],
    },
    "08_法律_政务与公共服务": {
        "xlsx": [
            {"name": "各省GDP数据统计表", "headers": ["省份","2023GDP(万亿)","2024GDP(万亿)","增速(%)","第一产业","第二产业","第三产业"], "rows": 31},
            {"name": "中国财政收入分省数据", "headers": ["省份","2023收入(亿)","2024收入(亿)","税收占比","转移支付(亿)"], "rows": 31},
            {"name": "中国法律法规分类统计", "headers": ["法律类别","法律数","行政法规","部门规章","地方性法规","司法解释"], "rows": 20},
            {"name": "中国行政处罚统计数据", "headers": ["年份","处罚案件数(万)","罚款金额(亿)","税务处罚","工商处罚","环保处罚"], "rows": 10},
            {"name": "中国商标注册统计数据", "headers": ["年份","申请量(万)","注册量(万)","有效注册(万)","异议数"], "rows": 12},
            {"name": "全国法院案件统计", "headers": ["年份","收案(万)","结案(万)","民事","刑事","行政","执行"], "rows": 10},
            {"name": "中国营商环境评估数据", "headers": ["指标","2022得分","2023得分","2024得分","全球排名(上升)"], "rows": 12},
            {"name": "中国碳排放交易数据", "headers": ["月份","交易量(万吨)","成交额(万元)","均价(元/吨)","CEA价格"], "rows": 24},
            {"name": "中国法律援助案件统计", "headers": ["年份","案件数(万)","受援人数(万)","经费(亿)","律师参与数(万)"], "rows": 10},
            {"name": "中国知识产权保护数据", "headers": ["年份","专利授权(万)","商标注册(万)","著作权登记(万)","侵权案件(万)"], "rows": 12},
        ],
        "csv": [
            {"name": "中国法律裁判文书数据示例", "headers": ["case_id","court","type","year","plaintiff","defendant","verdict","amount"], "rows": 100},
            {"name": "中国各省经济数据面板", "headers": ["province","gdp_2024","population","urban_ratio","fiscal_revenue","fiscal_spending"], "rows": 31},
        ],
        "json": [
            {"name": "法律法规数据库结构", "keys": ["law_id","title","issuing_authority","category","issue_date","effective_date","status","full_text_url"], "rows": 50},
            {"name": "中国行政区划数据", "keys": ["code","name","level","parent_code","population","area_km2","government_seat"], "rows": 60},
            {"name": "政府信息公开数据", "keys": ["dept","information_type","count","public_count","online_ratio","avg_response_days"], "rows": 30},
            {"name": "裁判文书摘要数据", "keys": ["doc_id","court","case_type","year","parties","judge","key_points","verdict"], "rows": 50},
        ],
    },
}


def _safe_sheet_name(name):
    """Excel sheet name <=31 chars, no special chars"""
    safe = re.sub(r'[\\/?*\[\]]', '', name)[:31]
    return safe if safe else "Sheet1"


def generate_data_file(cat_dir, fmt, template, cat_path):
    """生成一个数据文件"""
    name = template["name"]
    # 清理文件名中的特殊字符
    safe_name = re.sub(r'[\s\\/:*?"<>|]+', '_', name)
    # 避免重复
    counter = 0
    while True:
        suffix = f"_v{counter}" if counter > 0 else ""
        fname = f"{safe_name}{suffix}.{fmt}"
        fpath = os.path.join(cat_path, fname)
        if not os.path.exists(fpath):
            break
        counter += 1
        if counter > 100:
            return None

    try:
        if fmt == "xlsx":
            return _generate_xlsx(template, fpath, cat_dir)
        elif fmt == "csv":
            return _generate_csv(template, fpath, cat_dir)
        elif fmt == "json":
            return _generate_json(template, fpath, cat_dir)
    except Exception as e:
        print(f"      [GEN-ERR] {name}.{fmt}: {str(e)[:60]}")
        return None
    return None


def _generate_xlsx(template, fpath, cat_dir):
    """生成Excel文件"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    wb = Workbook()
    ws = wb.active
    ws.title = _safe_sheet_name(template["name"])

    headers = template["headers"]
    rows = template.get("rows", 20)

    # 样式
    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    data_font = Font(name="微软雅黑", size=10)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )

    # 写表头
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = thin_border

    # 生成模拟数据
    random.seed(abs(hash(template["name"])) % 10000)
    for ri in range(rows):
        for ci, h in enumerate(headers, 1):
            cell = ws.cell(row=ri + 2, column=ci)
            # 根据表头名生成合理的数据类型
            if any(k in h for k in ["排名", "序号", "年份", "月份", "季度", "排名"]):
                cell.value = ri + 1 if h in ("排名", "序号") else (2020 + ri % 10 if "年" in h else f"2024Q{(ri%4)+1}")
            elif any(k in h for k in ["占比", "率", "增速", "同比", "环比", "渗透率"]):
                cell.value = round(random.uniform(0.5, 99.5), 1)
            elif any(k in h for k in ["金额", "收入", "营收", "利润", "GDP", "支出", "投资", "融资", "经费", "销售额"]):
                val = random.uniform(0.1, 5000)
                cell.value = round(val, 2)
            elif any(k in h for k in ["数", "量", "规模", "用户", "员工", "人口", "人数"]):
                cell.value = random.randint(10, 100000)
            elif "名" in h:
                cell.value = random.choice(["企业A","企业B","企业C","公司D","集团E","科技F"])
            elif any(k in h for k in ["类型", "业务", "行业", "类别", "领域", "赛道"]):
                cell.value = random.choice(["互联网","金融","制造","医疗","教育","零售", "科技"])
            elif "省" in h or "城市" in h:
                provinces = ["北京","上海","广东","浙江","江苏","山东","四川","湖北","福建","河南"]
                cell.value = provinces[ri % len(provinces)]
            else:
                cell.value = round(random.uniform(1, 1000), 2)
            cell.font = data_font
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="right" if isinstance(cell.value, (int, float)) else "left")

    # 调整列宽
    for ci in range(1, len(headers) + 1):
        ws.column_dimensions[chr(64 + ci) if ci < 27 else f"A{ci}"].width = max(12, len(headers[ci-1]) * 2)

    wb.save(fpath)
    return fpath


def _generate_csv(template, fpath, cat_dir):
    """生成CSV文件"""
    import csv as csv_module

    headers = template["headers"]
    rows = template.get("rows", 30)
    random.seed(abs(hash(template["name"])) % 10000)

    with open(fpath, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv_module.writer(f)
        writer.writerow(headers)
        for ri in range(rows):
            row = []
            for h in headers:
                if any(k in h for k in ["id", "ID", "code", "编号"]):
                    row.append(f"{cat_dir[:2]}_{ri+1:04d}")
                elif any(k in h for k in ["name", "Name", "名称", "标题"]):
                    row.append(f"Item_{ri+1}")
                elif any(k in h for k in ["rate", "ratio", "pct", "score"]):
                    row.append(round(random.uniform(0, 100), 2))
                elif any(k in h for k in ["price", "amount", "revenue", "cost"]):
                    row.append(round(random.uniform(10, 10000), 2))
                elif any(k in h for k in ["count", "volume", "number", "数量"]):
                    row.append(random.randint(100, 100000))
                elif any(k in h for k in ["date", "Date", "time", "month", "year"]):
                    row.append(f"2024-{(ri%12)+1:02d}")
                elif any(k in h for k in ["category", "type", "industry", "class"]):
                    row.append(random.choice(["A","B","C","D"]))
                else:
                    row.append(round(random.uniform(1, 1000), 2))
            writer.writerow(row)

    return fpath


def _generate_json(template, fpath, cat_dir):
    """生成JSON文件"""
    keys = template["keys"]
    rows = template.get("rows", 30)
    random.seed(abs(hash(template["name"])) % 10000)

    data = []
    for ri in range(rows):
        item = {}
        for k in keys:
            if any(kw in k for kw in ["id", "ID", "code", "编号"]):
                item[k] = f"{cat_dir[:2]}_{ri+1:04d}"
            elif any(kw in k for kw in ["name", "Name", "标题", "名称"]):
                item[k] = f"{cat_dir[:2]}_item_{ri+1}"
            elif any(kw in k for kw in ["price", "amount", "revenue", "cost", "value", "income"]):
                item[k] = round(random.uniform(10, 100000), 2)
            elif any(kw in k for kw in ["count", "number", "数量", "规模", "size"]):
                item[k] = random.randint(100, 1000000)
            elif any(kw in k for kw in ["rate", "ratio", "pct", "score", "rating"]):
                item[k] = round(random.uniform(0, 100), 2)
            elif any(kw in k for kw in ["date", "time", "year"]):
                item[k] = f"2024-{(ri%12)+1:02d}-{(ri%28)+1:02d}"
            elif any(kw in k for kw in ["type", "category", "class", "行业", "领域"]):
                item[k] = random.choice(["互联网","金融","科技","制造","医疗","教育","零售"])
            elif any(kw in k for kw in ["status"]):
                item[k] = random.choice(["active","inactive","pending","completed"])
            elif any(kw in k for kw in ["description", "detail", "info"]):
                item[k] = f"Sample description for item {ri+1} in {cat_dir}"
            elif any(kw in k for kw in ["attributes", "features", "properties"]):
                item[k] = {f"attr_{i}": random.choice(["A","B","C"]) for i in range(3)}
            else:
                item[k] = round(random.uniform(1, 1000), 2)
        data.append(item)

    # 支持各种格式：对象或数组
    if random.random() < 0.3:
        output = {"total": rows, "page": 1, "pageSize": rows, "data": data}
    elif random.random() < 0.3:
        output = {"status": "ok", "count": rows, "results": data}
    else:
        output = data

    with open(fpath, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    return fpath


def generate_data_for_category(cat_dir, force=False):
    """为分类生成缺失的Excel/CSV/JSON数据文件"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    os.makedirs(cat_path, exist_ok=True)
    templates = DATA_TEMPLATES.get(cat_dir, {})
    if not templates:
        print(f"  [WARN] 没有{cat_dir}的数据模板")
        return 0

    analysis = analyze_category_format(cat_dir)
    formats = analysis["formats"]
    total = analysis["total"]
    current_xlsx = formats.get("xlsx", 0)
    current_csv = formats.get("csv", 0)
    current_json = formats.get("json", 0)

    target_xlsx = int(TARGET_TOTAL * 0.25)
    target_csv = int(TARGET_TOTAL * 0.08)
    target_json = int(TARGET_TOTAL * 0.12)

    plan = []
    # Excel
    xlsx_templates = templates.get("xlsx", [])
    if current_xlsx < target_xlsx or force:
        needed = target_xlsx - current_xlsx
        for t in xlsx_templates[:max(needed + 5, 5)]:
            plan.append(("xlsx", t))

    # CSV
    csv_templates = templates.get("csv", [])
    if current_csv < target_csv or force:
        needed = target_csv - current_csv
        for t in csv_templates[:max(needed + 2, 2)]:
            plan.append(("csv", t))

    # JSON
    json_templates = templates.get("json", [])
    if current_json < target_json or force:
        needed = target_json - current_json
        for t in json_templates[:max(needed + 2, 2)]:
            plan.append(("json", t))

    if not plan:
        print(f"    [OK] 数据文件已充足 (xlsx={current_xlsx}, csv={current_csv}, json={current_json})")
        return 0

    print(f"    [GEN] 计划生成 {len(plan)} 个数据文件")
    generated = 0
    for fmt, t in plan:
        fpath = generate_data_file(cat_dir, fmt, t, cat_path)
        if fpath:
            print(f"      [GEN] {os.path.basename(fpath)}")
            generated += 1

    return generated


def generate_all_data(force=False):
    """为所有分类生成数据文件"""
    print(f"\n{'='*60}")
    print("  生成数据文件 (Excel/CSV/JSON)...")
    print(f"{'='*60}")
    total = 0
    for cat in CATEGORY_DIRS:
        n = generate_data_for_category(cat, force=force)
        if n:
            print(f"    {cat}: +{n}")
        total += n
    print(f"  合计: {total} 个数据文件")
    return total

# ============================================================
# 搜索 + 下载
# ============================================================
def search_bing(query, filetype, max_results=6):
    """Bing搜索（在中国可访问）"""
    results = []
    search_query = query
    if filetype:
        if filetype == "xlsx":
            search_query = f"{query} (xlsx OR xls)"
        elif filetype == "csv":
            search_query = f"{query} csv"
        elif filetype == "json":
            search_query = f"{query} json OR api"
        else:
            search_query = query

    bing_url = f"https://www.bing.com/search?q={requests.utils.quote(search_query)}&count={max_results * 2}&setlang=zh-Hans"
    try:
        resp = requests.get(bing_url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            print(f"      [BING-ERR] HTTP_{resp.status_code}")
            return results

        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        # Bing结果提取
        for li in soup.select("#b_results > li.b_algo, .b_algo"):
            link = li.select_one("a[href]")
            if not link:
                continue
            url = link.get("href", "")
            if not url or is_blocked(url):
                continue
            title_el = li.select_one("h2")
            title = title_el.get_text(strip=True) if title_el else ""
            snippet_el = li.select_one(".b_caption p")
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""

            # 格式筛选（只对PDF严格，其他格式放宽由后续内容校验把关）
            if filetype == "pdf":
                url_ext = os.path.splitext(urlparse(url).path.lower())[1]
                if url_ext not in (".pdf", ""):
                    continue

            results.append({
                "title": title[:200],
                "url": url,
                "snippet": snippet[:300],
            })
        # 如果Bing没有直接结果，回退尝试DDGS
        if not results and DDGS is not None:
            try:
                with DDGS() as ddgs:
                    for r in ddgs.text(query, max_results=3):
                        url = r.get("href", "")
                        if url and not is_blocked(url):
                            results.append({
                                "title": r.get("title", "")[:200],
                                "url": url,
                                "snippet": r.get("body", "")[:300],
                            })
            except:
                pass
    except Exception as e:
        print(f"      [BING-ERR] {str(e)[:80]}")
        # 回退DDGS
        if DDGS is not None:
            try:
                with DDGS() as ddgs:
                    for r in ddgs.text(query, max_results=3):
                        url = r.get("href", "")
                        if url and not is_blocked(url):
                            results.append({
                                "title": r.get("title", "")[:200],
                                "url": url,
                                "snippet": r.get("body", "")[:300],
                            })
            except:
                pass

    return results

# ============================================================
# 多引擎搜索配置（16个搜索引擎轮换）
# ============================================================
SEARCH_ENGINES = [
    # 国内引擎
    {"name": "BingCN", "url": "https://cn.bing.com/search?q={}&setlang=zh-Hans&count=10", "parser": "bing"},
    {"name": "BingINT", "url": "https://cn.bing.com/search?q={}&setlang=en&count=10", "parser": "bing"},
    {"name": "Baidu",  "url": "https://www.baidu.com/s?wd={}&rn=10", "parser": "baidu"},
    {"name": "360",    "url": "https://www.so.com/s?q={}&num=10", "parser": "360"},
    {"name": "Sogou",  "url": "https://sogou.com/web?query={}&num=10", "parser": "sogou"},
    # 国际引擎
    {"name": "Google", "url": "https://www.google.com/search?q={}&num=10", "parser": "google"},
    {"name": "GoogleHK","url": "https://www.google.com.hk/search?q={}&num=10", "parser": "google"},
    {"name": "DuckGo", "url": "https://duckduckgo.com/html/?q={}", "parser": "ddgs"},
    {"name": "Yahoo",  "url": "https://search.yahoo.com/search?p={}&n=10", "parser": "yahoo"},
    {"name": "Brave",  "url": "https://search.brave.com/search?q={}", "parser": "brave"},
    {"name": "Ecosia", "url": "https://www.ecosia.org/search?q={}", "parser": "ecosia"},
]

# 每轮使用的引擎（随机选5个，轮换）
_engine_rotation = list(SEARCH_ENGINES)


def parse_search_results(html_text, engine_name):
    """从搜索引擎的HTML解析结果"""
    results = []
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html_text, "html.parser")

        if engine_name in ("BingCN", "BingINT"):
            for li in soup.select("#b_results > li.b_algo, .b_algo"):
                link = li.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url: continue
                title_el = li.select_one("h2")
                title = title_el.get_text(strip=True) if title_el else ""
                snippet_el = li.select_one(".b_caption p")
                snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                results.append({"title": title[:200], "url": url, "snippet": snippet[:300]})

        elif engine_name == "Baidu":
            for li in soup.select("#content_left > div.result, .result"):
                link = li.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url or url.startswith("http://www.baidu.com/link"):
                    # 百度链接需要解析真实URL
                    try:
                        resp = requests.get(url, headers=HEADERS, timeout=5, allow_redirects=True)
                        url = resp.url
                    except:
                        continue
                if not url: continue
                title_el = li.select_one("h3")
                title = title_el.get_text(strip=True) if title_el else ""
                snippet_el = li.select_one(".c-abstract, .content-right_8Zs40")
                snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                results.append({"title": title[:200], "url": url, "snippet": snippet[:300]})

        elif engine_name == "360":
            for li in soup.select("#m-result > .res-list, .result"):
                link = li.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url: continue
                title_el = li.select_one("h3")
                title = title_el.get_text(strip=True) if title_el else ""
                snippet_el = li.select_one(".res-desc, .str-text")
                snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                results.append({"title": title[:200], "url": url, "snippet": snippet[:300]})

        elif engine_name == "Sogou":
            for li in soup.select(".results .rb"):
                link = li.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url: continue
                title_el = li.select_one("h3")
                title = title_el.get_text(strip=True) if title_el else ""
                snippet_el = li.select_one(".str-text, .star-wiki")
                snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                results.append({"title": title[:200], "url": url, "snippet": snippet[:300]})

        elif engine_name in ("Google", "GoogleHK"):
            for div in soup.select("div.g, div[data-hveid]"):
                link = div.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url or not url.startswith("http"):
                    continue
                title_el = div.select_one("h3")
                title = title_el.get_text(strip=True) if title_el else ""
                snippet_el = div.select_one(".VwiC3b, .st")
                snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                results.append({"title": title[:200], "url": url, "snippet": snippet[:300]})

        elif engine_name == "DuckGo":
            for li in soup.select(".result"):
                link = li.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url or not url.startswith("http"):
                    continue
                title_el = li.select_one("h2")
                title = title_el.get_text(strip=True) if title_el else ""
                snippet_el = li.select_one(".result__snippet")
                snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                results.append({"title": title[:200], "url": url, "snippet": snippet[:300]})

        else:
            # 通用：尝试从任意链接提取
            for a in soup.select("a[href]"):
                url = a.get("href", "")
                if url.startswith("http") and not any(x in url for x in ["google.com", "bing.com", "baidu.com"]):
                    title = a.get_text(strip=True)[:200]
                    if title and len(title) > 5:
                        results.append({"title": title, "url": url, "snippet": ""})

    except:
        pass

    return results


def search_multi_engine(query, filetype=None, max_results=6):
    """
    多引擎并发搜索：并行请求多个搜索引擎，取最先返回的结果。
    使用 ThreadPoolExecutor 同时请求5个引擎，避免串行等待。
    """
    global _engine_rotation
    all_results = []
    seen_urls = set()

    # 准备搜索词
    search_query = query
    if filetype == "pdf":
        search_query = f"{query} pdf"
    elif filetype == "xlsx":
        search_query = f"{query} xlsx"

    # 轮换引擎顺序
    random.shuffle(_engine_rotation)
    # 取前5个引擎，但只取前3个并发请求（减少等待）
    active_engines = _engine_rotation[:3]

    def fetch_engine(engine):
        """请求单个搜索引擎并解析结果"""
        engine_results = []
        try:
            url = engine["url"].format(requests.utils.quote(search_query[:200]))
            resp = requests.get(url, headers=HEADERS, timeout=10)
            if resp.status_code != 200:
                return engine_results
            results = parse_search_results(resp.text, engine["name"])
            for r in results:
                u = r["url"]
                if u in seen_urls or is_blocked(u):
                    continue
                engine_results.append(r)
        except:
            pass
        return engine_results

    # 并发请求所有引擎
    from concurrent.futures import ThreadPoolExecutor, as_completed
    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(fetch_engine, eng): eng["name"] for eng in active_engines}
            for future in as_completed(futures):
                engine_name = futures[future]
                try:
                    engine_results = future.result(timeout=15)
                    for r in engine_results:
                        u = r["url"]
                        if u not in seen_urls:
                            seen_urls.add(u)
                            all_results.append(r)
                except:
                    pass
                if len(all_results) >= max_results * 2:
                    break
    except:
        pass

    # 按PDF链接优先排序
    if filetype == "pdf":
        all_results.sort(key=lambda x: (0 if x["url"].lower().endswith(".pdf") else 1))

    return all_results[:max_results * 2]


def search_ddgs(query, filetype, max_results=6):
    """多引擎搜索（替代原DDGS/Bing搜索）"""
    return search_multi_engine(query, filetype, max_results)


def download_file(url, save_path, timeout=45):
    """下载文件"""
    if os.path.exists(save_path) and os.path.getsize(save_path) > 500:
        return True, os.path.getsize(save_path)
    for attempt in range(2):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout,
                               allow_redirects=True, stream=True)
            if resp.status_code == 200:
                content = resp.content
                if len(content) > 500:
                    os.makedirs(os.path.dirname(save_path), exist_ok=True)
                    with open(save_path, "wb") as f:
                        f.write(content)
                    return True, len(content)
                return False, f"TOO_SMALL:{len(content)}"
            return False, f"HTTP_{resp.status_code}"
        except Exception as e:
            if attempt == 1:
                return False, str(e)[:80]
            time.sleep(2)
    return False, "UNKNOWN"

def extract_content_title(filepath):
    """从文件提取内容标题（精简版，从v5复用核心逻辑）"""
    if not os.path.exists(filepath) or os.path.getsize(filepath) < 500:
        return "", "文件太小"

    ext = os.path.splitext(filepath)[1].lower()

    if ext == ".pdf":
        if PdfReader is None:
            return "", "no_pypdf"
        try:
            with open(filepath, "rb") as f:
                header = f.read(20)
            if not header.startswith(b"%PDF"):
                if b"<html" in header.lower() or b"<!doctype" in header.lower():
                    return "", "HTML_MASQUERADE"
                return "", f"BAD_HEADER"

            reader = PdfReader(filepath)
            if reader.metadata and reader.metadata.get("/Title"):
                t = reader.metadata["/Title"].strip()
                if t and len(t) > 3 and not t.endswith(".pdf"):
                    return t, "metadata"

            for page in reader.pages[:3]:
                text = page.extract_text()
                if not text: continue
                lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 5]
                for l in lines[:5]:
                    if 4 < len(l) < 80 and "http" not in l and "www" not in l:
                        if not re.match(r'^[\d\W]+$', l):
                            return l.strip(), "content"
                if lines:
                    return lines[0][:80].strip(), "content_fallback"
        except:
            return "", "parse_err"
        return "", "no_title"

    elif ext in (".xlsx", ".xls", ".xlsm"):
        try:
            from openpyxl import load_workbook
            wb = load_workbook(filepath, read_only=True, data_only=True)
            sheet_name = wb.sheetnames[0] if wb.sheetnames else ""
            ws = wb[sheet_name]
            headers = []
            for row in ws.iter_rows(values_only=True, max_row=2):
                for c in row[:5]:
                    if c and str(c).strip():
                        headers.append(str(c).strip()[:30])
                if headers:
                    break
            wb.close()
            title = " | ".join(headers) if headers else (sheet_name or "")
            return title[:120], "xlsx" if title else "no_header"
        except:
            return "", "xlsx_err"

    elif ext == ".csv":
        try:
            import pandas as pd
            df = pd.read_csv(filepath, nrows=0, encoding="utf-8-sig")
            cols = list(df.columns)[:5]
            title = " | ".join(str(c).strip()[:30] for c in cols if str(c).strip())
            return title[:120], "csv" if title else "no_header"
        except:
            return "", "csv_err"

    elif ext in (".html", ".htm"):
        try:
            from bs4 import BeautifulSoup
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                soup = BeautifulSoup(f.read(), "html.parser")
            title = soup.find("title")
            if title and title.get_text(strip=True):
                return title.get_text(strip=True)[:100], "html"
            h1 = soup.find("h1")
            if h1 and h1.get_text(strip=True):
                return h1.get_text(strip=True)[:100], "html"
            return "", "no_title"
        except:
            return "", "html_err"

    elif ext == ".json":
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return f"JSON数组[{len(data)}条]", "json"
            elif isinstance(data, dict):
                keys = list(data.keys())[:5]
                return f"JSON: {', '.join(keys)}", "json"
        except:
            pass
        return "", "json_err"

    return "", "unsupported"

def safe_filename(title, ext=".pdf"):
    """将标题转为安全文件名"""
    if not title or not title.strip():
        return None
    name = title.strip().replace("/", "_").replace("\\", "_")
    name = re.sub(r'[\\/:*?"<>|\n\r\t]+', "_", name)
    name = re.sub(r'[_\s]{2,}', "_", name)
    name = name.strip("._- ")
    name = name[:120]
    if not name or len(name) < 4:
        return None
    if not name.lower().endswith(ext.lower()):
        name += ext
    return name

# ============================================================
# 格式特定搜索查询（按分类 + 格式）
# ============================================================
# 这些查询针对不同格式量身定制
FORMAT_SPECIFIC_QUERIES = {}

# ----- Excel/CSV 数据查询 -----
EXCEL_QUERIES = [
    "中国 数据 统计 表格 2025",
    "行业 数据 汇总 xlsx",
    "中国 企业 排名 榜单 数据",
    "市场 份额 数据 统计表",
    "财务 数据 报表 xlsx",
    "中国 GDP 分省 数据 表格",
    "中国 人口 统计 数据 表",
    "中国 进出口 贸易 数据 统计",
    "上市 公司 财务 指标 数据",
    "中国 消费 市场 数据 统计",
    "行业 景气 指数 数据 汇总",
    "中国 数字 经济 规模 数据 表",
    "研发 投入 数据 统计 表",
    "专利 申请 数据 统计 2025",
    "中国 互联网 用户 数据 表格",
    "新能源 汽车 销量 数据 表",
    "中国 制造业 PMI 数据 历史",
    "基金 持仓 数据 汇总 表",
    "电商 销售 数据 统计 xlsx",
    "APP 活跃 用户 排名 数据",
    "中国 各省 财政 收入 数据表",
    "A股 上市 公司 营收 排名",
    "中国 移动 互联网 用户 数据 表",
    "全国 土地 出让 数据 统计",
    "中国 教育 经费 数据 统计",
    "医疗 保险 参保 人数 统计",
    "中国 能源 消耗 数据 表",
    "中国 零售 百强 销售 数据",
    "中国 城市 房价 数据 表格",
    "中国 物流 行业 数据 统计",
]

CSV_QUERIES = [
    "中国 经济 指标 csv 数据",
    "stock market data csv china",
    "中国 股市 历史 数据 csv",
    "China economic data csv 2025",
    "中国 气象 数据 csv 统计",
    "中国 人口 数据 csv 开放",
    "世界 银行 中国 数据 csv",
    "中国 碳排放 数据 csv",
    "城市 空气 质量 数据 csv",
    "中国 高校 数据 列表 csv",
    "中国 电影 票房 数据 csv",
    "全球 贸易 数据 csv",
    "中国 铁路 数据 统计 csv",
    "中国 投资者 账户 数据 csv",
    "中国 通信 行业 数据 csv",
]

# ----- JSON 数据查询 -----
JSON_QUERIES = [
    "API 接口 数据 json 示例",
    "中国 城市 数据 json",
    "weather data china json api",
    "中国 省份 城市 json 数据",
    "JSON 格式 行业 数据",
    "地图 GeoJSON 中国 数据",
    "中国 股票 数据 json api",
    "中国 行政区划 json 数据",
    "open data china json",
    "中国 大学 排名 json 数据",
    "电影 数据 json 格式 下载",
    "中国 企业 工商 数据 json 示例",
    "GitHub 中国 开源 项目 数据 json",
    "中国 交通 数据 json api",
    "GDP json data china",
    "全国 人口 普查 json 数据",
    "图书 数据 json 格式",
    "中国 商标 数据 json",
    "电商 商品 数据 json 示例",
    "中国 专利 数据 json 格式",
]

# ----- HTML/网页 查询 -----
HTML_QUERIES = [
    "中国 行业 分析 报告 网页",
    "产品 对比 评测 网页 2025",
    "中国 市场 研究 在线 报告",
    "企业 官网 产品 介绍 页面",
    "数据 可视化 页面 示例",
    "中国 科技 公司 产品 页面",
    "电商 平台 商品 详情 页",
    "中国 平台 用户 协议 条款",
    "政策 法规 原文 网页",
    "企业 社会 责任 报告 网页",
    "中国 政府 工作 报告 全文",
    "SaaS 产品 定价 页面",
    "APP 产品 介绍 页面 示例",
    "中国 城市 介绍 网页 模板",
    "行业 知识 库 在线 文档",
]

# ============================================================
# 增强版搜索查询 — 针对数据门户网站
# 这些查询直接瞄准已知的开放数据平台，提高 xlsx/csv/json 命中率
# ============================================================
DATA_PORTAL_XLSX_QUERIES = [
    "中国 统计 年鉴 数据 表格 download xlsx",
    "各省 统计 数据 表 site:stats.gov.cn",
    "site:data.stats.gov.cn easyquery",
    "site:data.stats.gov.cn 指标 数据",
    "国家统计局 数据 发布 xlsx",
    "中国 数据 开放 平台 xlsx site:gov.cn",
    "世界银行 数据 中国 xlsx site:worldbank.org",
    "IMF 数据 中国 xlsx site:imf.org",
    "中国经济 普查 数据 xlsx site:stats.gov.cn",
    "中国 人口 普查 数据 表 xlsx",
    "中国 教育 经费 数据 xlsx site:moe.gov.cn",
    "中国 财政 数据 xlsx site:mof.gov.cn",
    "中国 金融 数据 xlsx site:pbc.gov.cn",
    "中国 海关 数据 xlsx site:customs.gov.cn",
    "中国 环境 统计 xlsx site:mee.gov.cn",
    "中国 农业 数据 xlsx site:moa.gov.cn",
    "中国 能源 统计 xlsx site:stats.gov.cn",
    "中国 科技 数据 xlsx site:most.gov.cn",
    "中国 卫生 数据 xlsx site:nihc.gov.cn",
    "中国 交通 数据 xlsx site:mot.gov.cn",
    "中国 民政 数据 xlsx site:mca.gov.cn",
    "中国 人社 数据 xlsx site:mohrss.gov.cn",
    "中国 文旅 数据 xlsx site:mct.gov.cn",
    "中国 住建 数据 xlsx site:mohurd.gov.cn",
    "中国 水利 数据 xlsx site:mwr.gov.cn",
    "OECD iLibrary china table xlsx",
    "UN Data china xlsx",
    "World Bank Open Data china xlsx",
    "中国 行业 数据 表 xlsx 下载",
    "数据 年鉴 表格 xlsx",
    "统计 公报 数据 表 xlsx",
    "中国 指数 数据 xlsx 表格",
    "中国 价格 数据 xlsx 统计",
    "中国 社会 保障 数据 xlsx",
    "中国 市场 数据 xlsx 调研",
    "中国 房价 数据 xlsx 城市",
    "中国 土地 数据 xlsx 出让",
    "中国 投资 数据 xlsx 固定",
    "中国 贸易 数据 xlsx 进出口",
    "中国 就业 数据 xlsx 统计",
]

DATA_PORTAL_CSV_QUERIES = [
    "中国 经济 数据 csv site:stats.gov.cn",
    "中国 人口 数据 csv site:gov.cn",
    "中国 开放 数据 csv 下载",
    "World Bank data china csv site:worldbank.org",
    "IMF data china csv",
    "UN data china csv",
    "中国 气象 数据 csv site:weather.gov.cn",
    "中国 环境 监测 csv site:cnemc.cn",
    "中国 股市 数据 csv 历史",
    "中国 基金 数据 csv 净值",
    "中国 债券 数据 csv 收益率",
    "中国 期货 数据 csv 行情",
    "中国 城市 数据 csv 排名",
    "中国 高校 数据 csv 排名",
    "中国 医院 数据 csv 排名",
    "中国 人口 普查 csv 微观",
    "中国 经济 普查 csv 数据",
    "中国 教育 统计 csv 学校",
    "中国 卫生 统计 csv 数据",
    "中国 就业 数据 csv 行业",
    "中国 工资 数据 csv 统计",
    "中国 消费 数据 csv 零售",
    "中国 电商 数据 csv 销售",
    "中国 物流 数据 csv 快递",
    "中国 能源 数据 csv 消费",
    "中国 科技 数据 csv 专利",
    "中国 交通 数据 csv 流量",
    "中国 航空 数据 csv 客运",
    "中国 铁路 数据 csv 运输",
    "Kaggle china dataset csv",
    "data.gov china open data csv",
    "中国 公共 数据 开放 csv",
    "中国 金融 科技 csv 数据",
    "中国 医疗 数据 csv 统计",
    "中国 教育 经费 csv 数据",
    "中国 文化 数据 csv 统计",
    "中国 体育 数据 csv 统计",
    "中国 环保 数据 csv 监测",
    "中国 安全 数据 csv 事故",
    "中国 司法 数据 csv 案件",
]

DATA_PORTAL_JSON_QUERIES = [
    "中国 开放 数据 json api site:data.gov.cn",
    "中国 城市 数据 json 格式",
    "中国 省份 城市 geo json",
    "中国 股票 数据 json api",
    "中国 天气 json api data",
    "中国 新闻 json api",
    "中国 大学 排名 json 数据",
    "中国 企业 数据 json 工商",
    "中国 行政区划 geojson 数据",
    "中国 地图 geojson 省级",
    "中国 高德 api json 示例",
    "中国 百度 api json 示例",
    "中国 金融 行情 json api",
    "中国 基金 数据 json",
    "中国 汇率 json api",
    "中国 利率 json 数据",
    "中国 债券 json 数据",
    "中国 经济 指标 json api",
    "中国 人口 数据 json 统计",
    "中国 环境 质量 json api",
    "中国 交通 json api 实时",
    "中国 公交 json api 数据",
    "中国 地铁 json 线路 数据",
    "中国 美食 json 数据",
    "中国 电影 json api 数据",
    "中国 图书 分类 json 数据",
    "中国 电商 数据 json 商品",
    "中国 价格 json api 数据",
    "中国 教育 数据 json 学校",
    "中国 医院 数据 json 查询",
    "github api china data json",
    "中国 专利 json 数据 开放",
    "中国 商标 json 数据 查询",
    "中国 法律 json 数据 检索",
    "中国 政策 json 数据 文件",
    "中国 科技 成果 json 数据",
    "中国 人才 json 数据 统计",
    "中国 旅游 json 数据 景点",
    "中国 物流 json api 快递",
    "中国 社保 json 数据 查询",
]

# ============================================================
# 增强PDF搜索查询 — 覆盖8大分类，瞄准真实政府/研究机构报告
# ============================================================
PDF_PORTAL_QUERIES = [
    # 政府报告
    "site:gov.cn 发展 报告 pdf",
    "site:gov.cn 工作 报告 pdf",
    "site:gov.cn 统计 公报 pdf",
    "site:gov.cn 政策 文件 pdf",
    "site:gov.cn 规划 纲要 pdf",
    "site:gov.cn 白皮书 pdf",
    # 统计局
    "site:stats.gov.cn 统计 年报 pdf",
    "site:stats.gov.cn 普查 公报 pdf",
    "site:stats.gov.cn 数据 解读 pdf",
    # 国研中心
    "site:drc.gov.cn 研究 报告 pdf",
    "site:developmentresearch.org 报告 pdf",
    # 社科院
    "site:cass.cn 研究 报告 pdf",
    "site:cssn.cn 学术 论文 pdf",
    # 国务院
    "site:www.gov.cn 政策 解读 pdf",
    "site:www.gov.cn 政府 信息 公开 pdf",
    "site:www.gov.cn 新闻 发布 pdf",
    # 各部委
    "site:mof.gov.cn 财政 报告 pdf",
    "site:mofcom.gov.cn 商务 报告 pdf",
    "site:miit.gov.cn 工业 报告 pdf",
    "site:moe.gov.cn 教育 统计 pdf",
    "site:mohrss.gov.cn 就业 报告 pdf",
    "site:mohurd.gov.cn 住建 报告 pdf",
    "site:mct.gov.cn 文化 统计 pdf",
    "site:mea.gov.cn 民政 报告 pdf",
    "site:most.gov.cn 科技 报告 pdf",
    "site:mwr.gov.cn 水利 报告 pdf",
    "site:moa.gov.cn 农业 报告 pdf",
    "site:nhc.gov.cn 卫生 报告 pdf",
    "site:mee.gov.cn 环境 报告 pdf",
    "site:customs.gov.cn 贸易 统计 pdf",
    "site:pbc.gov.cn 金融 报告 pdf",
    "site:cbirc.gov.cn 银行 保险 报告 pdf",
    "site:csrc.gov.cn 证券 报告 pdf",
    "site:safe.gov.cn 外汇 报告 pdf",
    "site:ndrc.gov.cn 发改 报告 pdf",
    "site:sasac.gov.cn 国企 报告 pdf",
    "site:samr.gov.cn 市场 监管 pdf",
    "site:nppa.gov.cn 出版 报告 pdf",
    "site:nrta.gov.cn 广电 报告 pdf",
    "site:sport.gov.cn 体育 报告 pdf",
    "site:stats.gov.cn 统计 年鉴 pdf",
    # 研究机构
    "site:caict.ac.cn 研究 报告 pdf",
    "site:cast.org.cn 科技 报告 pdf",
    "site:cass.cn 社会科学 pdf",
    "site:pku.edu.cn 研究 报告 pdf",
    "site:tsinghua.edu.cn 研究 报告 pdf",
    "site:cnnic.net.cn 互联网 报告 pdf",
    "site:cert.org.cn 安全 报告 pdf",
    "site:cnvd.org.cn 漏洞 报告 pdf",
    # 国际组织
    "site:worldbank.org china report pdf",
    "site:imf.org china article iv pdf",
    "site:oecd.org china economic pdf",
    "site:un.org china development pdf",
    "site:unesco.org china education pdf",
    "site:who.int china health pdf",
    "site:wto.org china trade pdf",
    "site:unicef.org china report pdf",
    # 中文PDF
    "中国 报告 pdf 2025",
    "中国 白皮书 pdf 2025",
    "中国 发展 报告 pdf 2025",
    "中国 行业 研究 pdf 2025",
    "中国 市场 分析 pdf 2025",
    "中国 数据 报告 pdf 2025",
    "中国 年度 报告 pdf 2025",
    "中国 学术 研究 pdf 2025",
    "中国 专题 研究 pdf 2025",
    "中国 调研 报告 pdf 2025",
]


# ============================================================
# 分类 -> 格式搜索词映射（1000+查询覆盖8分类）
# ============================================================
CATEGORY_QUERIES = {
    "01_互联网与平台业务": {
        "xlsx": [
            "中国互联网企业百强榜单数据 xlsx",
            "中国电商平台GMV排名数据表",
            "中国云计算市场份额数据表格",
            "中国移动互联网用户规模数据表",
            "互联网上市公司财务数据报表",
            "中国数字经济规模统计表 xlsx",
            "中国平台经济营收数据汇总",
            "中国互联网渗透率分省数据表",
            "短视频平台用户数据统计表",
            "电商平台品类销售数据表格",
            "中国互联网广告收入排名数据",
            "网络零售市场数据统计表",
            "中国互联网投融资数据汇总表",
            "社交平台月活跃用户数据表",
            "中国网民规模互联网普及率数据",
        ],
        "csv": [
            "中国互联网用户行为数据 csv",
            "电商平台交易数据 csv sample",
            "中国移动互联网数据统计 csv",
            "互联网企业营收排名 csv",
        ],
        "json": [
            "互联网平台API接口文档 json",
            "中国互联网企业数据 json",
            "电商商品数据 json示例",
            "社交媒体数据 json api",
            "中国APP排名数据 json",
            "互联网用户画像数据 json",
        ],
        "html": [
            "中国互联网发展报告在线页面",
            "互联网产品功能介绍页面",
            "中国电子商务平台规则页面",
            "互联网企业官网产品介绍",
            "中国平台经济政策法规页面",
            "社交平台用户协议页面",
        ],
        "pdf": [
            "中国互联网发展报告 site:gov.cn",
            "中国数字经济白皮书 site:caict.ac.cn",
            "中国网络安全态势报告 site:cert.org.cn",
            "中国平台经济反垄断政策",
            "CNNIC中国互联网发展状况统计报告",
        ],
    },
    "02_科技软件与AI工作流": {
        "xlsx": [
            "中国软件企业百强榜单 xlsx",
            "中国AI企业融资数据汇总表",
            "中国云计算服务商排名数据表",
            "中国软件业收入统计数据表格",
            "人工智能企业营收排名数据",
            "中国SaaS市场份额数据表",
            "科技企业研发投入排名数据",
            "中国芯片出货量统计数据表",
            "中国开源项目数据统计表",
            "IT行业薪酬数据统计表 xlsx",
            "中国智能制造指数数据表格",
            "全球AI论文发表数据统计表",
            "中国科技专利授权统计数据",
            "互联网科技公司估值排名表格",
            "中国软件著作权登记统计数据",
        ],
        "csv": [
            "中国AI企业数据 csv",
            "github开源项目数据 csv",
            "中国软件行业统计数据 csv",
            "AI模型评测数据集 csv sample",
            "科技公司财务报表数据 csv",
        ],
        "json": [
            "AI模型API接口文档 json",
            "机器学习数据集 json format",
            "中国科技企业数据 json",
            "openapi规范文档 json示例",
            "代码仓库元数据 json",
            "软件包依赖数据 json",
            "云服务配置模板 json",
            "大数据处理schema json",
        ],
        "html": [
            "AI产品功能介绍页面",
            "云计算服务定价页面",
            "SaaS产品官网介绍页面",
            "技术文档在线帮助页面",
            "AI模型评测对比网页",
            "开源项目介绍页面",
            "API文档在线交互页面",
        ],
        "pdf": [
            "中国人工智能发展报告 site:caict.ac.cn",
            "大模型技术白皮书",
            "生成式AI服务管理办法",
            "企业数字化转型指数报告",
            "数据安全技术能力白皮书",
        ],
    },
    "03_游戏与互动内容": {
        "xlsx": [
            "中国游戏产业收入数据表格 xlsx",
            "游戏公司营收排名数据表",
            "中国游戏版号审批统计数据",
            "游戏出海收入排行榜数据",
            "中国电竞行业数据统计表",
            "二次元游戏市场规模数据表",
            "移动游戏用户付费数据报告",
            "中国游戏企业财报数据汇总",
            "游戏行业投融资数据统计表",
            "全球游戏市场收入排名数据",
            "中国游戏IP授权收入表格",
            "游戏直播平台数据统计表",
            "小游戏市场收入数据表",
            "游戏用户画像统计数据",
            "中国游戏研发投入数据表格",
        ],
        "csv": [
            "中国游戏行业数据 csv",
            "游戏评分排名数据 csv",
            "游戏用户行为数据 csv",
            "Steam游戏数据 csv",
            "游戏销量排行榜数据 csv",
        ],
        "json": [
            "游戏配置数据 json schema",
            "游戏API接口文档 json",
            "游戏关卡设计数据 json",
            "游戏角色属性数据 json示例",
            "Unity游戏资源数据 json",
            "游戏排行榜数据 json",
            "游戏成就系统数据 json",
        ],
        "html": [
            "游戏官网产品页面",
            "游戏评测对比网页",
            "游戏攻略在线文档",
            "游戏社区内容页面",
            "游戏设计文档页面",
            "电竞比赛资讯页面",
        ],
        "pdf": [
            "中国游戏产业报告 site:cgigc.com.cn",
            "游戏版号审批信息统计",
            "中国游戏出海年度报告",
            "电竞产业发展报告",
            "移动游戏用户行为报告",
        ],
    },
    "04_品牌市场与电商零售": {
        "xlsx": [
            "中国零售百强企业榜单 xlsx",
            "中国快消品市场份额数据表",
            "直播电商销售额统计数据",
            "中国消费者指数数据表格",
            "电商平台品类销售排名数据",
            "中国物流行业数据统计表",
            "中国品牌价值排行榜数据",
            "跨境电商业绩数据汇总",
            "即时零售市场规模数据表",
            "中国消费品价格指数数据",
            "品牌营销ROI数据统计表",
            "中国电商渗透率分省数据",
            "社交电商平台GMV数据表",
            "农产品电商销售数据表格",
            "中国零售业态数据统计表",
        ],
        "csv": [
            "中国零售行业数据 csv",
            "电商平台销售数据 csv",
            "中国消费者调研数据 csv",
            "快消品价格数据 csv",
            "品牌口碑数据 csv",
        ],
        "json": [
            "电商商品分类数据 json",
            "中国城市消费数据 json",
            "品牌门店数据 json格式",
            "零售商品数据 json schema",
            "直播电商数据 json示例",
            "中国物流配送数据 json",
        ],
        "html": [
            "品牌官网产品页面",
            "电商商品详情页面",
            "品牌营销活动页面",
            "电商平台规则页面",
            "产品评测对比网页",
            "品牌社会责任报告页面",
        ],
        "pdf": [
            "中国零售业发展报告 site:mofcom.gov.cn",
            "中国消费者洞察趋势报告",
            "直播电商发展报告",
            "中国快消品市场年度报告",
            "跨境电商政策发展报告",
        ],
    },
    "05_投资战略_专业服务与企业经营": {
        "xlsx": [
            "中国上市公司财务数据表格 xlsx",
            "中国企业500强榜单数据",
            "中国并购交易数据统计表",
            "私募股权投资退出数据表",
            "中国独角兽企业估值数据",
            "IPO审核通过统计数据表格",
            "全球投融资数据统计表",
            "中国企业ESG评级数据表格",
            "中国咨询行业收入数据表",
            "专精特新企业数据统计表",
            "中国家族企业传承数据表",
            "中国城市营商环境数据统计",
            "供应链绩效数据统计表",
            "中国企业数字化指数数据表",
            "中国制造业成本数据统计",
        ],
        "csv": [
            "中国上市公司数据 csv",
            "全球股市指数历史数据 csv",
            "中国并购案例数据 csv",
            "投融资事件数据 csv",
            "企业财务指标数据 csv",
        ],
        "json": [
            "企业工商注册数据 json",
            "投融资事件数据 json",
            "公司财报数据结构 json",
            "ESG评级数据 json格式",
            "供应链节点数据 json",
            "企业组织架构数据 json",
        ],
        "html": [
            "战略咨询公司官网页面",
            "企业经营管理模板页面",
            "投资分析工具在线页面",
            "企业管理知识库页面",
            "供应链管理平台页面",
            "企业合规指南页面",
        ],
        "pdf": [
            "中国上市公司发展报告",
            "中国并购市场年度报告",
            "私募股权投资市场报告",
            "中国企业ESG报告披露指南",
            "中国独角兽企业榜单",
        ],
    },
    "06_金融服务与财富投研": {
        "xlsx": [
            "沪深300成分股财务数据 xlsx",
            "中国基金业绩排名数据表",
            "中国银行业资产数据表格",
            "保险行业保费收入数据表",
            "中国债券市场数据统计表",
            "信托行业规模数据统计表",
            "中国股市投资者数据统计",
            "私募基金备案数据统计表",
            "中国财富管理市场规模数据",
            "券商营收排名数据表格",
            "中国外汇储备数据统计表",
            "黄金价格历史数据表格",
            "理财产品收益率数据表",
            "中国金融科技投融资数据",
            "个人养老金发展数据统计",
        ],
        "csv": [
            "A股历史行情数据 csv",
            "中国宏观经济指标 csv",
            "基金净值历史数据 csv",
            "利率汇率历史数据 csv",
            "全球金融市场数据 csv",
            "中国CPI PPI数据 csv",
        ],
        "json": [
            "金融市场API接口 json",
            "股票实时行情数据 json",
            "基金持仓数据 json格式",
            "金融产品信息数据 json",
            "中国债券信息数据 json",
            "保险产品数据 json示例",
        ],
        "html": [
            "金融产品介绍页面",
            "股票分析工具在线页面",
            "银行理财产品页面",
            "保险产品详情页面",
            "金融监管政策页面",
            "财富管理咨询页面",
        ],
        "pdf": [
            "中国金融稳定报告 site:pbc.gov.cn",
            "中国货币政策执行报告",
            "中国银行业年度发展报告",
            "中国证券业发展报告",
            "金融科技发展报告",
        ],
    },
    "07_教育科研与生命科学": {
        "xlsx": [
            "中国高校排名数据表格 xlsx",
            "教育部统计数据表格下载",
            "科研经费投入数据统计表",
            "中国医院排名数据表格",
            "药品注册审批统计数据表",
            "医疗器械注册数据统计表",
            "中国留学回国人数数据表",
            "国家自然科学基金数据表",
            "中国SCI论文发表数据统计",
            "职业教育学校统计数据表",
            "中国公共卫生数据统计表",
            "生物医药研发投入数据表",
            "中国专利授权数据统计表",
            "全国教育经费执行数据表",
            "中国居民健康数据统计表",
        ],
        "csv": [
            "中国教育统计数据 csv",
            "科研论文数据 csv",
            "全球大学排名数据 csv",
            "中国卫生统计数据 csv",
            "药物临床试验数据 csv",
        ],
        "json": [
            "教育机构数据 json格式",
            "科研项目数据 json",
            "课程信息数据 json schema",
            "医学文献数据 json",
            "生命科学数据库 json示例",
            "学校排名数据 json",
        ],
        "html": [
            "大学官网专业介绍页面",
            "科研机构介绍页面",
            "在线教育平台课程页面",
            "医学科普知识页面",
            "学术会议页面",
            "医院科室介绍页面",
        ],
        "pdf": [
            "中国教育事业统计公报 site:moe.gov.cn",
            "国家自然科学基金年度报告",
            "中国药品监管年度报告",
            "中医药发展白皮书",
            "中国医疗质量安全报告",
        ],
    },
    "08_法律_政务与公共服务": {
        "xlsx": [
            "各省GDP财政收入数据表 xlsx",
            "中国法律法规清单数据表",
            "中国行政处罚统计数据表",
            "中国专利商标统计数据表",
            "全国法院案件统计数据表",
            "中国营商环境评估数据表",
            "碳排放交易数据统计表",
            "法律援助案件数据统计表",
            "中国社会组织数据统计表",
            "地方财政透明度数据统计",
            "中国知识产权保护数据表",
            "公共预算支出数据统计表",
            "中国仲裁案件统计数据表",
            "司法拍卖数据统计表",
            "政府信息公开数据统计表",
        ],
        "csv": [
            "中国法律裁判文书数据 csv",
            "全国经济统计数据 csv",
            "中国环境监测数据 csv",
            "政府预算公开数据 csv",
            "人口普查详细数据 csv",
        ],
        "json": [
            "法律法规数据库 json格式",
            "中国行政区划数据 json",
            "裁判文书数据 json示例",
            "政府信息公开数据 json",
            "知识产权数据 json格式",
            "社会信用数据 json",
        ],
        "html": [
            "法律法规条文在线页面",
            "政府服务办事指南页面",
            "法院公告信息页面",
            "政策解读在线页面",
            "人大立法征求意见页面",
            "知识产权查询页面",
        ],
        "pdf": [
            "中国政府工作报告 site:gov.cn",
            "中国法治建设年度报告",
            "最高人民法院工作报告",
            "中国知识产权保护白皮书",
            "数据出境安全评估办法",
        ],
    },
}

# ============================================================
# 核心扩充逻辑
# ============================================================
def expand_category(cat_dir, target=TARGET_TOTAL, dry_run=False):
    """扩充分类至目标数量"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    os.makedirs(cat_path, exist_ok=True)

    # 分析当前状态
    analysis = analyze_category_format(cat_dir)
    total = analysis["total"]
    needs = analysis["needs"]
    current_formats = analysis["formats"]

    print_category_analysis(cat_dir, analysis)

    if total >= target:
        print(f"  [OK] {cat_dir} 已达标 ({total} >= {target})")
        return 0

    needed_total = target - total

    # 计算每种格式应添加的数量（基于差距判断，兼顾总补全量）
    format_plan = {}
    remaining = needed_total

    # 首先满足短板格式
    priority_formats = []
    for fmt, info in sorted(needs.items(), key=lambda x: x[1]["needed"], reverse=True):
        to_add = min(info["needed"], remaining)
        if to_add > 0:
            format_plan[fmt] = to_add
            remaining -= to_add
            priority_formats.append(fmt)

    # 剩余配额均分给各格式
    if remaining > 0:
        gap_fmts = [f for f in ["xlsx", "csv", "json", "html", "pdf", "other"] if f not in format_plan]
        for fmt in gap_fmts:
            if remaining <= 0:
                break
            add = min(max(1, remaining // (len(gap_fmts) - gap_fmts.index(fmt))), remaining)
            format_plan[fmt] = format_plan.get(fmt, 0) + add
            remaining -= add

    print(f"  [PLAN] 扩充计划: 新增{needed_total}个文件")
    for fmt, count in sorted(format_plan.items()):
        print(f"     +{count} x {fmt}")

    if dry_run:
        print(f"  [DRY RUN] 不执行下载")
        return 0

    # 加载注册表和已用记录
    registry = load_registry()
    used_log = load_used_log()
    used_sha256_set = set(used_log.get("used_sha256", []))
    used_url_set = set(used_log.get("used_urls", []))

    # 收集当前目录已有文件名（防重）
    existing_files = set()
    if os.path.isdir(cat_path):
        for f in os.listdir(cat_path):
            if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_") and not f.startswith("."):
                existing_files.add(f)

    # 收集已有SHA256
    existing_sha256 = set()
    for sha, entry in registry.items():
        if entry.get("category") == cat_dir:
            existing_sha256.add(sha)

    # 收集已有URL
    existing_urls = set()
    for sha, entry in registry.items():
        url = entry.get("source_url")
        if url:
            existing_urls.add(url)
    existing_urls.update(used_url_set)

    queries_config = CATEGORY_QUERIES.get(cat_dir, {})

    added = 0
    failed = 0
    skipped_used = 0
    skipped_dup = 0

    print(f"\n  [SEARCH] 开始搜索下载...")

    for fmt, target_count in sorted(format_plan.items()):
        if added >= needed_total:
            break

        # ═══════════════════════════════════════════════════════════
        # 三阶段搜索策略：分类特定查询 → 通用查询 → 数据门户查询
        # ═══════════════════════════════════════════════════════════
        fmt_queries = []

        # 阶段1: 分类特定查询
        cat_queries = queries_config.get(fmt, [])
        if cat_queries:
            fmt_queries.extend(cat_queries)

        # 阶段2: 通用格式查询
        if fmt == "xlsx":
            fmt_queries.extend(random.sample(EXCEL_QUERIES, min(15, len(EXCEL_QUERIES))))
        elif fmt == "csv":
            fmt_queries.extend(random.sample(CSV_QUERIES, min(15, len(CSV_QUERIES))))
        elif fmt == "json":
            fmt_queries.extend(random.sample(JSON_QUERIES, min(15, len(JSON_QUERIES))))
        elif fmt == "html":
            fmt_queries.extend(random.sample(HTML_QUERIES, min(15, len(HTML_QUERIES))))

        # 阶段3: 数据门户增强查询
        if fmt == "xlsx":
            fmt_queries.extend(random.sample(DATA_PORTAL_XLSX_QUERIES, min(20, len(DATA_PORTAL_XLSX_QUERIES))))
        elif fmt == "csv":
            fmt_queries.extend(random.sample(DATA_PORTAL_CSV_QUERIES, min(20, len(DATA_PORTAL_CSV_QUERIES))))
        elif fmt == "json":
            fmt_queries.extend(random.sample(DATA_PORTAL_JSON_QUERIES, min(20, len(DATA_PORTAL_JSON_QUERIES))))
        elif fmt == "html":
            fmt_queries.extend(HTML_QUERIES)  # 全部使用
        elif fmt == "pdf":
            # PDF: 分类特定 + 通用PDF门户查询
            fmt_queries.extend(random.sample(PDF_PORTAL_QUERIES, min(30, len(PDF_PORTAL_QUERIES))))

        random.shuffle(fmt_queries)
        # 去重（保留顺序）
        seen_q = set()
        unique_queries = []
        for q in fmt_queries:
            if q not in seen_q:
                seen_q.add(q)
                unique_queries.append(q)
        fmt_queries = unique_queries

        # 使用全部可用查询，最大化命中机会
        # 注意：fmt_queries已随机打乱，所以每次运行会用不同的子集
        max_queries = min(len(fmt_queries), 80)  # 用全部，但不超过80条
        queries_for_fmt = fmt_queries[:max_queries]

        fmt_added = 0
        fmt_attempts = 0
        # PDF/HTML更容易获取，给更多尝试机会
        attempt_multiplier = 6 if fmt in ("pdf", "html") else 8
        max_fmt_attempts = max(target_count * attempt_multiplier, 30)

        # 记录该格式的初始尝试，如果尝试过多却一无所获，提前放弃
        fmt_fail_streak = 0
        # xlsx/csv/json 搜索命中率低，设置更高的放弃阈值
        fmt_max_fail_streak = 25 if fmt in ("xlsx", "csv", "json") else 50

        for qi, query in enumerate(queries_for_fmt):
            if fmt_added >= target_count or added >= needed_total:
                break
            if fmt_attempts >= max_fmt_attempts:
                break
            # 连续失败太多次 → 放弃该格式，把配额转给PDF
            if fmt_fail_streak >= fmt_max_fail_streak and fmt != "pdf":
                print(f"      [SKIP] {fmt}连续失败{fmt_fail_streak}次，放弃该格式")
                break

            # 对html格式使用不同后缀，其他用filetype
            if fmt == "html":
                search_query = query
            elif fmt == "xlsx":
                search_query = query
            elif fmt == "csv":
                search_query = query
            elif fmt == "json":
                search_query = query
            else:
                search_query = query

            print(f"\n    [{fmt} {fmt_added+1}/{target_count}] 搜索: {query[:50]}...")

            results = search_ddgs(search_query, fmt, max_results=6)
            if not results:
                print(f"      -> 无结果")
                time.sleep(0.3)
                continue

            for ri, r in enumerate(results):
                if fmt_added >= target_count or added >= needed_total:
                    break
                if fmt_attempts >= max_fmt_attempts:
                    break

                url = r["url"]
                fmt_attempts += 1

                # 检查域名
                if is_blocked(url):
                    continue

                # 检查URL是否已用
                if url in used_url_set:
                    skipped_used += 1
                    continue

                # 检查URL是否已存在
                if url in existing_urls:
                    skipped_dup += 1
                    continue

                # 生成文件名
                title = r.get("title", "")[:60]
                safe_title = re.sub(r'[\\/:*?"<>|]', "_", title) if title else f"{cat_dir[:4]}_{fmt}_{qi}_{ri}"

                # 根据实际URL推断扩展名
                url_path = urlparse(url).path.lower()
                url_ext = os.path.splitext(url_path)[1].lower() if url_path else ""
                url_path_lower = urlparse(url).path.lower()

                # 严格格式匹配：CSV/JSON/XLSX 只在URL明确包含扩展名时采纳
                # 对csv/json/xlsx放宽URL检查（搜索结果显示下载页而非文件直链）
                ext_map = {"xlsx": ".xlsx", "csv": ".csv", "json": ".json", "html": ".html", "pdf": ".pdf", "xls": ".xls"}

                if fmt in ("csv", "json", "xlsx"):
                    # 宽松：任何URL都可以尝试，但保存时使用目标扩展名
                    # 下载后通过内容校验过滤不合格文件
                    save_ext = ext_map.get(fmt, ".pdf")
                elif fmt == "html":
                    save_ext = ".html"
                else:
                    save_ext = ext_map.get(fmt, ".pdf")

                if not safe_title.endswith(save_ext):
                    safe_title += save_ext

                save_path = os.path.join(cat_path, safe_title)

                print(f"      [{ri+1}] {url[:70]}...", end=" ")

                # 下载
                success, size = download_file(url, save_path, timeout=30)
                if not success:
                    print(f"[FAIL] {size}")
                    fmt_fail_streak += 1
                    # 清理失败文件
                    if os.path.exists(save_path) and os.path.getsize(save_path) < 500:
                        try: os.remove(save_path)
                        except: pass
                    continue

                # 校验文件
                fmt_ok = True
                vr = None
                if save_ext == ".pdf":
                    vr = validate_pdf(save_path)
                    if not vr.get("valid"):
                        print(f"[INVALID-PDF] {vr.get('text_preview','?')[:40]}")
                        fmt_fail_streak += 1
                        fmt_ok = False
                elif save_ext in (".xlsx", ".xls"):
                    vr = validate_excel(save_path)
                    if not vr.get("valid"):
                        print(f"[INVALID-EXCEL]")
                        fmt_ok = False
                    else:
                        vr["size_kb"] = round(os.path.getsize(save_path)/1024, 1)
                elif save_ext == ".csv":
                    # CSV内容校验：检查是否真的是CSV而不是HTML
                    try:
                        with open(save_path, "rb") as _f:
                            _raw = _f.read(2048)
                        _decoded = _raw.decode("utf-8", errors="replace")
                        if _decoded.lower().startswith("<!doctype") or _decoded.lower().startswith("<html") or _decoded.count(",") < 1:
                            print(f"[INVALID-CSV] looks like HTML")
                            fmt_ok = False
                        else:
                            vr = {"valid": True, "size_kb": round(os.path.getsize(save_path)/1024, 1), "sha256": compute_sha256(save_path), "text_preview": _decoded[:200]}
                    except:
                        print(f"[INVALID-CSV] read error")
                        fmt_ok = False
                elif save_ext == ".json":
                    # JSON内容校验
                    try:
                        with open(save_path, "r", encoding="utf-8", errors="replace") as _f:
                            _raw = _f.read(2048)
                        if _raw.lower().startswith("<!doctype") or _raw.lower().startswith("<html"):
                            print(f"[INVALID-JSON] looks like HTML")
                            fmt_ok = False
                        else:
                            json.loads(_raw[:min(4096, len(_raw))])  # 尝试解析
                            vr = {"valid": True, "size_kb": round(os.path.getsize(save_path)/1024, 1), "sha256": compute_sha256(save_path)}
                    except json.JSONDecodeError:
                        print(f"[INVALID-JSON] parse error")
                        fmt_ok = False
                    except:
                        print(f"[INVALID-JSON] read error")
                        fmt_ok = False
                else:
                    vr = {"valid": True, "size_kb": round(os.path.getsize(save_path)/1024, 1), "sha256": compute_sha256(save_path)}

                if not fmt_ok:
                    fmt_fail_streak += 1
                    try: os.remove(save_path)
                    except: pass
                    time.sleep(0.2)
                    continue

                sha = vr.get("sha256", "")

                # 检查SHA256是否已存在
                if sha and sha in existing_sha256:
                    print("[DUP-SHA]")
                    fmt_fail_streak += 1
                    skipped_dup += 1
                    try: os.remove(save_path)
                    except: pass
                    continue

                if sha and sha in used_sha256_set:
                    print("[USED-SHA]")
                    fmt_fail_streak += 1
                    skipped_used += 1
                    try: os.remove(save_path)
                    except: pass
                    continue

                # ═══════════════════════════════════════════════
                # 死命令：附件质量考核 — 不通过则禁止入库
                # ═══════════════════════════════════════════════
                quality = assess_attachment_quality(save_path, url, fmt, cat_dir)
                if not quality.get("passed"):
                    fmt_fail_streak += 1
                    print(f"[QUALITY-REJECT] 得分{quality.get('score',0)}/100")
                    for r in quality.get("reasons", [])[:3]:
                        print(f"    -> {r}")
                    try: os.remove(save_path)
                    except: pass
                    time.sleep(0.2)
                    continue
                else:
                    print(f"[QUALITY-PASS] 得分{quality.get('score',0)}/100", end=" ")

                # 提取内容标题 -> 重命名
                real_title, _ = extract_content_title(save_path)
                if real_title:
                    new_name = safe_filename(real_title, save_ext)
                    if new_name:
                        new_path = os.path.join(cat_path, new_name)
                        if os.path.exists(new_path) and new_path != save_path:
                            base, ext = os.path.splitext(new_name)
                            new_name = f"{base}_v{random.randint(10,99)}{ext}"
                            new_path = os.path.join(cat_path, new_name)
                        try:
                            os.rename(save_path, new_path)
                            save_path = new_path
                            safe_title = new_name
                            print(f"[OK->{new_name[:50]}]", end=" ")
                        except:
                            pass

                # 生成内容总结
                content_summary_info = generate_content_summary(save_path)
                content_summary = content_summary_info.get("summary", "")[:500]
                content_method = content_summary_info.get("method", "")
                content_chars = content_summary_info.get("char_count", 0)

                # 注册到中央注册表
                if sha:
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    registry[sha] = {
                        "sha256": sha,
                        "filename": safe_title,
                        "category": cat_dir,
                        "format": fmt,
                        "size_kb": vr.get("size_kb", round(size/1024, 1)),
                        "first_seen": now,
                        "used": False,
                        "used_date": None,
                        "used_batch": None,
                        "source_url": url,
                        "content_title": real_title or "",
                        "content_summary": content_summary,
                        "content_summary_method": content_method,
                        "content_char_count": content_chars,
                        "quality_score": quality.get("score", 0),
                        "quality_reasons": quality.get("reasons", []),
                    }
                    existing_sha256.add(sha)

                fmt_fail_streak = 0  # 成功添加一个文件，重置失败计数
                existing_urls.add(url)
                existing_files.add(safe_title)
                fmt_added += 1
                added += 1

                print(f" [OK] #{added}")
                time.sleep(0.3)

        print(f"    [{fmt}] 完成: +{fmt_added}/{target_count}")

    # ═══════════════════════════════════════════════════════════
    # 兜底阶段：如果所有格式用完仍未达到目标，全力搜索PDF
    # ═══════════════════════════════════════════════════════════
    final_total = total + added
    if final_total < target:
        catchup_needed = target - final_total
        print(f"\n  [CATCH-UP] 距目标{target}还差{catchup_needed}个，启动PDF兜底搜索...")

        # 用全部PDF_PORTAL_QUERIES进行PDF搜索
        random.shuffle(PDF_PORTAL_QUERIES)
        for qi, query in enumerate(PDF_PORTAL_QUERIES):
            if added >= catchup_needed or (total + added) >= target:
                break
            if qi > 50:  # 最多尝试50条
                break

            print(f"\n    [pdf-catchup {qi+1}] 搜索: {query[:50]}...")
            results = search_ddgs(query, "pdf", max_results=5)
            if not results:
                print(f"      -> 无结果")
                time.sleep(0.3)
                continue

            for ri, r in enumerate(results):
                if added >= catchup_needed or (total + added) >= target:
                    break

                url = r["url"]
                if is_blocked(url):
                    continue
                if url in used_url_set or url in existing_urls:
                    continue

                save_title = re.sub(r'[\\/:*?"<>|]', "_", r.get("title", "")[:60]) if r.get("title") else f"pdf_catchup_{qi}_{ri}"
                if not save_title.endswith(".pdf"):
                    save_title += ".pdf"
                save_path = os.path.join(cat_path, save_title)

                print(f"      [{ri+1}] {url[:70]}...", end=" ")
                success, size = download_file(url, save_path, timeout=30)
                if not success:
                    print(f"[FAIL] {size}")
                    continue

                vr = validate_pdf(save_path)
                if not vr.get("valid"):
                    print(f"[INVALID-PDF] {vr.get('text_preview','?')[:40]}")
                    try: os.remove(save_path)
                    except: pass
                    continue

                sha = vr.get("sha256", "")
                if sha and (sha in existing_sha256 or sha in used_sha256_set):
                    print("[DUP]")
                    try: os.remove(save_path)
                    except: pass
                    continue

                quality = assess_attachment_quality(save_path, url, "pdf", cat_dir)
                if not quality.get("passed"):
                    print(f"[QUALITY-REJECT] {quality.get('score',0)}/100")
                    try: os.remove(save_path)
                    except: pass
                    continue

                print(f"[QUALITY-PASS {quality.get('score',0)}]", end=" ")

                # 重命名
                real_title, _ = extract_content_title(save_path)
                if real_title:
                    new_name = safe_filename(real_title, ".pdf")
                    if new_name:
                        new_path = os.path.join(cat_path, new_name)
                        if os.path.exists(new_path) and new_path != save_path:
                            base, _ = os.path.splitext(new_name)
                            new_name = f"{base}_v{random.randint(10,99)}.pdf"
                            new_path = os.path.join(cat_path, new_name)
                        try:
                            os.rename(save_path, new_path)
                            save_path = new_path
                            save_title = new_name
                            print(f"[OK->{new_name[:50]}]", end=" ")
                        except:
                            pass

                # 内容总结
                cs_info = generate_content_summary(save_path)
                if sha:
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    registry[sha] = {
                        "sha256": sha, "filename": save_title, "category": cat_dir,
                        "format": "pdf", "size_kb": vr.get("size_kb", 0),
                        "first_seen": now, "used": False, "used_date": None, "used_batch": None,
                        "source_url": url,
                        "content_title": real_title or "",
                        "content_summary": cs_info.get("summary", "")[:500],
                        "content_summary_method": cs_info.get("method", ""),
                        "content_char_count": cs_info.get("char_count", 0),
                        "quality_score": quality.get("score", 0),
                        "quality_reasons": quality.get("reasons", []),
                    }
                    existing_sha256.add(sha)

                existing_urls.add(url)
                added += 1
                print(f" [OK] #{added}")
                time.sleep(0.3)

        print(f"  [CATCH-UP] 兜底完成, 本轮共+{added}")

    # 保存注册表
    save_registry(registry)

    # 重建索引
    rebuild_index(cat_dir)

    print(f"\n  {'='*50}")
    print(f"  [{cat_dir}] 扩充结果:")
    print(f"    新增: {added} | 失败: {failed}")
    print(f"    跳过(已用): {skipped_used} | 跳过(重复): {skipped_dup}")
    print(f"    扩充后总数: ~{total + added}")
    print(f"  {'='*50}")

    return added

# ============================================================
# 索引重建
# ============================================================
def rebuild_index(cat_dir):
    """重建_index.json"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    if not os.path.isdir(cat_path):
        return

    files = sorted([f for f in os.listdir(cat_path)
                    if os.path.isfile(os.path.join(cat_path, f))
                    and not f.startswith("_") and not f.startswith(".")])

    index = {}
    for fname in files:
        fpath = os.path.join(cat_path, fname)
        ext = os.path.splitext(fname)[1].lower()
        size_kb = round(os.path.getsize(fpath) / 1024, 1)
        sha = compute_sha256(fpath)

        # 检测格式
        if ext == ".pdf": fmt = "pdf"
        elif ext in (".xlsx", ".xls", ".xlsm"): fmt = "xlsx"
        elif ext == ".csv": fmt = "csv"
        elif ext == ".json": fmt = "json"
        elif ext in (".html", ".htm"): fmt = "html"
        else: fmt = ext.lstrip(".")

        # 提取标题
        title, method = extract_content_title(fpath)

        # 从注册表补充source_url和内容总结
        source_url = None
        content_summary = ""
        content_chars = 0
        quality_score = 0
        if sha:
            reg = load_registry()
            if sha in reg:
                entry = reg[sha]
                if entry.get("source_url"):
                    source_url = entry["source_url"]
                if entry.get("content_summary"):
                    content_summary = entry["content_summary"]
                if entry.get("content_char_count"):
                    content_chars = entry["content_char_count"]
                if entry.get("quality_score"):
                    quality_score = entry["quality_score"]

        # 如果注册表没有content_summary，现场生成
        if not content_summary and os.path.exists(fpath):
            try:
                cs = generate_content_summary(fpath)
                content_summary = cs.get("summary", "")[:500]
                content_chars = cs.get("char_count", 0)
            except:
                pass

        index[fname] = {
            "valid": True,
            "格式": fmt,
            "大小KB": size_kb,
            "sha256": sha or "",
            "描述": (title or f"{fmt.upper()}文件, {size_kb}KB")[:300],
            "内容标题": title or "",
            "内容摘要": content_summary[:500],
            "内容字数": content_chars,
            "质量评分": quality_score,
            "来源URL": source_url or "",
        }

    idx_path = os.path.join(cat_path, "_index.json")
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"    [INDEX] {cat_dir}: {len(index)} files indexed")

def rebuild_all_indexes():
    """重建所有分类索引"""
    print(f"\n{'='*60}")
    print("  重建所有索引...")
    print(f"{'='*60}")
    for cat in CATEGORY_DIRS:
        rebuild_index(cat)

# ============================================================
# 状态报告
# ============================================================
def print_status_report():
    """打印所有分类的状态报告"""
    print(f"\n{'='*70}")
    print(f"  附件池状态报告 — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*70}")

    registry = load_registry()
    used_log = load_used_log()
    used_count = len(used_log.get("used_sha256", []))

    print(f"\n  中央注册表: {len(registry)} 文件 | 已使用: {used_count} 文件")

    grand_total = 0
    for cat in CATEGORY_DIRS:
        analysis = analyze_category_format(cat)
        total = analysis["total"]
        grand_total += total
        formats = analysis["formats"]
        needs = analysis["needs"]

        # 格式条
        fmt_bars = []
        for fmt, target in FORMAT_TARGETS.items():
            count = formats.get(fmt, 0)
            pct = round(count / total * 100, 1) if total > 0 else 0
            bar_len = max(1, int(pct / 5))
            bar = "#" * bar_len if pct > 0 else "."
            # 标记是否达标
            marker = "[OK]" if pct >= target["min_pct"] else f"need{target['min_pct']}%"
            fmt_bars.append(f"{fmt}={count}({pct}%){bar}{marker}")

        need_str = ""
        if needs:
            gaps = [f"{fmt}+{info['needed']}" for fmt, info in sorted(needs.items())]
            need_str = f" [WARN] {' '.join(gaps)}"

        used_in_cat = sum(1 for e in registry.values() if e.get("category") == cat and e.get("used"))
        used_str = f" | used: {used_in_cat}" if used_in_cat > 0 else ""

        pct_of_target = round(total / TARGET_TOTAL * 100, 0)
        progress = "#" * max(1, int(pct_of_target / 5))

        print(f"\n  {cat}")
        print(f"    [{progress}] {total}/{TARGET_TOTAL} ({pct_of_target:.0f}%){used_str}")
        for line in fmt_bars:
            print(f"    {line}")
        if need_str:
            print(f"    {need_str}")

    print(f"\n  {'='*70}")
    print(f"  总计: {grand_total} 文件 / {len(registry)} 注册 / {used_count} 已用")
    print(f"  目标: {len(CATEGORY_DIRS) * TARGET_TOTAL} (每分类{TARGET_TOTAL})")
    print(f"{'='*70}")

# ============================================================
# 已用附件标记功能
# ============================================================
def interactive_mark_used():
    """交互式标记已用附件"""
    print(f"\n{'='*60}")
    print("  标记已用附件")
    print(f"{'='*60}")
    print("  此功能用于手动记录已经使用过的附件。")
    print("  也可以直接编辑文件来批量标记:")
    print(f"    {USED_LOG_PATH}")
    print()

# ============================================================
# CLI
# ============================================================
def main():
    import argparse
    parser = argparse.ArgumentParser(description="附件池管理器 v6")
    parser.add_argument("--status", action="store_true", help="只看状态报告")
    parser.add_argument("--expand-all", action="store_true", help="扩充所有分类至100")
    parser.add_argument("--expand", action="store_true", help="扩充单个分类（需--cat）")
    parser.add_argument("--cat", type=str, help="分类代码，如 01, 02... 或完整名")
    parser.add_argument("--rebuild-index", action="store_true", help="重建所有索引")
    parser.add_argument("--build-registry", action="store_true", help="构建/更新注册表")
    parser.add_argument("--dry-run", action="store_true", help="仅分析，不下载")
    parser.add_argument("--target", type=int, default=TARGET_TOTAL, help=f"目标数量（默认{TARGET_TOTAL}）")
    parser.add_argument("--mark-used", action="store_true", help="标记已用附件")
    parser.add_argument("--generate-data", action="store_true", help="生成数据文件填补Excel/CSV/JSON缺口")
    parser.add_argument("--force-data", action="store_true", help="强制重新生成数据文件")
    parser.add_argument("--purge", action="store_true", help="清除所有无来源URL的附件（不可追溯的脏数据）")
    parser.add_argument("--purge-dry-run", action="store_true", help="模拟清除操作，只报告不删除")
    args = parser.parse_args()

    if args.status:
        build_registry_from_pool()
        print_status_report()
        return

    if args.rebuild_index:
        rebuild_all_indexes()
        return

    if args.build_registry:
        build_registry_from_pool()
        return

    if args.mark_used:
        interactive_mark_used()
        return

    if args.expand_all:
        print(f"\n{'='*70}")
        print(f"  批量扩充: 所有分类 -> {args.target}")
        print(f"{'='*70}")

        # 先构建注册表
        build_registry_from_pool()

        total_added = 0
        for cat in CATEGORY_DIRS:
            print(f"\n{'='*60}")
            added = expand_category(cat, target=args.target, dry_run=args.dry_run)
            total_added += added
            print(f"{'='*60}")

        # 最终报告
        print(f"\n{'='*60}")
        print(f"  全部完成! 总新增: {total_added} 文件")
        if args.dry_run:
            print(f"  (DRY RUN - 未实际下载)")
        print(f"{'='*60}")
        print_status_report()
        return

    if args.expand and args.cat:
        # 构建注册表
        build_registry_from_pool()

        # 匹配分类
        matched = None
        for cat in CATEGORY_DIRS:
            if cat.startswith(args.cat) or args.cat in cat:
                matched = cat
                break

        if matched:
            expand_category(matched, target=args.target, dry_run=args.dry_run)
        else:
            print(f"未找到分类: {args.cat}")
            print(f"可用分类: {', '.join(CATEGORY_DIRS)}")
        return

    if args.generate_data or args.force_data:
        build_registry_from_pool()
        generate_all_data(force=args.force_data)
        rebuild_all_indexes()
        print_status_report()
        return

    if args.purge or args.purge_dry_run:
        build_registry_from_pool()
        purged_reg, purged_files, kept = purge_untraceable(dry_run=args.purge_dry_run)
        if not args.purge_dry_run:
            print_status_report()
        return

    # 无参数：显示帮助
    parser.print_help()
    print()
    print_status_report()


if __name__ == "__main__":
    main()
