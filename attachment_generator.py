"""
阶段1.5：二期附件获取模块 - 真实网络搜索+下载版
核心原则：所有附件通过真实网络搜索获取，杜绝AI生成虚假数据
v3.2: 下载后读取附件内容 + 强化中文附件优先
依赖：requests, bs4, duckduckgo-search, PyPDF2
"""
import os
import json
import random
import time
import shutil
import hashlib
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS
from urllib.parse import urlparse

from config import (
    ATTACHMENT_FORMATS, ATTACHMENT_SOURCE_RULES, BASE_DIR, CATEGORY_SEARCH_DOMAINS,
    MEDIA_BLOCKED_DOMAINS, ENGLISH_ONLY_INDICATORS,
)
from llm_client import client

# 全局计数器：当前批次已收集的外国附件数量
_FOREIGN_ATTACHMENT_COUNT = 0
_MAX_FOREIGN_ATTACHMENTS = 1  # 每批次最多允许1个外国附件

# 域名去重数据库
VISITED_DOMAINS_PATH = os.path.join(BASE_DIR, "visited_domains.json")

def load_visited_domains():
    if os.path.exists(VISITED_DOMAINS_PATH):
        with open(VISITED_DOMAINS_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def save_visited_domains(domains):
    with open(VISITED_DOMAINS_PATH, 'w', encoding='utf-8') as f:
        json.dump(domains, f, ensure_ascii=False, indent=2)

def extract_domain(url):
    try:
        return urlparse(url).netloc
    except:
        return ""

def filter_by_domain_diversity(urls, visited_domains, max_per_domain=2):
    """过滤URL列表，优先选择未访问过的域名"""
    domain_count = {}
    fresh = []  # 未访问过的域名
    old = []    # 已访问过的域名
    for url_data in urls:
        domain = extract_domain(url_data.get("url", ""))
        if not domain:
            continue
        url_data["_domain"] = domain
        domain_count[domain] = domain_count.get(domain, 0) + 1
        if domain_count[domain] > max_per_domain:
            continue
        if domain not in visited_domains:
            fresh.append(url_data)
        else:
            old.append(url_data)
    return fresh + old  # 未访问过的优先

# 附件池已废弃 — 所有附件均通过真实网络搜索获取
# 见 visited_domains.json 用于域名去重


def ensure_dirs(task_folder):
    os.makedirs(task_folder, exist_ok=True)


# ============================================================
# 真实网络搜索
# ============================================================
def search_real_files(query, file_type=None, max_results=5):
    """
    搜索真实可下载文件
    返回: [{"title": "...", "url": "...", "snippet": "..."}, ...]
    """
    results = []
    search_query = query
    if file_type:
        search_query = f"{query} filetype:{file_type}"

    try:
        with DDGS() as ddgs:
            for r in ddgs.text(search_query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", "")[:200],
                })
    except Exception as e:
        print(f"      [WARN] ddgs搜索失败: {e}")
        try:
            with DDGS() as ddgs:
                for r in ddgs.text(query, max_results=max_results):
                    results.append({
                        "title": r.get("title", ""),
                        "url": r.get("href", ""),
                        "snippet": r.get("body", "")[:200],
                    })
        except Exception as e2:
            print(f"      [WARN] 备选搜索也失败: {e2}")

    return results


def generate_multi_angle_queries(topic, file_type):
    """
    为采集主题生成3个不同角度的搜索短语（对应instructions.md规则）
    必须包含：非中文来源 + 学术/研究报告 + 行业媒体/独立博客

    【核心改进】避免使用三级目录标签（如"动效反馈与错误状态处理"）直接搜索，
    而是根据场景描述中出现的真实业务领域构建有意义的搜索词。
    """
    cat1 = topic.get('一级目录', '')
    cat2 = topic.get('二级目录', '')
    cat3 = topic.get('三级目录', '')
    scenario = topic.get('场景描述', '')
    year = datetime.now().year

    # 从场景描述中提取真实业务关键词（而非分类标签）
    # 场景描述通常包含真实行业/领域信息
    domain_keywords = extract_domain_keywords(cat1, cat2, cat3, scenario)

    # 核心中英文关键词
    core_cn = domain_keywords.get('cn', cat1)
    core_en = domain_keywords.get('en', cat1)

    queries = []

    # 角度1：英文来源（学术/国际报告）
    if file_type:
        queries.append(f"{core_en} {year} report filetype:{file_type}")
    else:
        queries.append(f"{core_en} {year} industry report analysis")

    # 角度2：中文研究报告/白皮书
    if file_type:
        queries.append(f"{core_cn} {year} 研究报告 filetype:{file_type}")
    else:
        queries.append(f"{core_cn} {year} 研究报告 行业分析")

    # 角度3：行业数据/统计
    if file_type:
        queries.append(f"{core_cn} {year} 数据 统计 filetype:{file_type}")
    else:
        queries.append(f"{core_cn} {year} 数据 统计 报告")

    return queries


# 业务领域→搜索关键词映射（避免直接使用分类标签搜索）
_DOMAIN_KEYWORD_MAP = {
    "游戏": {"cn": "游戏行业 中国游戏市场", "en": "China gaming industry market"},
    "投资": {"cn": "投资分析 行业研究", "en": "investment analysis industry research"},
    "金融": {"cn": "金融行业 银行业", "en": "China financial banking sector"},
    "房地产": {"cn": "房地产市场 资产配置", "en": "China real estate market"},
    "医疗": {"cn": "医疗健康 生物医药", "en": "healthcare biotech pharmaceutical"},
    "教育": {"cn": "教育行业 学术研究", "en": "education academic research"},
    "电商": {"cn": "电商行业 零售市场", "en": "e-commerce retail market"},
    "法律": {"cn": "法律法规 数据合规", "en": "China regulation compliance law"},
    "政务": {"cn": "政府政策 公共数据", "en": "China government policy"},
    "品牌": {"cn": "品牌营销 消费者研究", "en": "brand marketing consumer research"},
    "互联网": {"cn": "互联网行业 平台经济", "en": "internet platform economy"},
    "科技": {"cn": "科技行业 AI人工智能", "en": "technology AI artificial intelligence"},
    "企业": {"cn": "企业管理 供应链", "en": "enterprise management supply chain"},
    "内容": {"cn": "内容产业 数字媒体", "en": "digital media content industry"},
}


def extract_domain_keywords(cat1, cat2, cat3, scenario):
    """从分类+场景中提取真实业务搜索关键词"""
    # 先尝试从场景描述提取（场景描述通常由LLM生成，包含具体行业信息）
    keywords = {'cn': '', 'en': ''}

    # 使用映射表匹配一级目录
    for domain_kw, mapping in _DOMAIN_KEYWORD_MAP.items():
        if domain_kw in cat1 or domain_kw in cat2:
            keywords = dict(mapping)
            break

    # 如果映射表没匹配到，用一级目录做关键词（去掉"与""和""、"）
    if not keywords.get('cn'):
        keywords['cn'] = cat1.replace("与", " ").replace("和", " ").replace("、", " ")
        keywords['en'] = keywords['cn']  # fallback

    # 检查场景描述中是否有真实行业名称（如"美团""电商""游戏"等），优先级更高
    if scenario:
        # 常见真实行业词检测
        real_industries = ["游戏", "电商", "零售", "金融", "银行", "保险", "医疗", "医药",
                          "汽车", "新能源", "房地产", "教育", "物流", "餐饮", "旅游",
                          "AI", "人工智能", "SaaS", "云计算", "半导体", "芯片"]
        found = []
        for ind in real_industries:
            if ind in scenario:
                found.append(ind)
        if found:
            keywords['cn'] = " ".join(found[:3]) + " 行业"

    return keywords


def try_direct_download(url, save_path, timeout=30, expected_format=None):
    """
    尝试直接下载文件（不通过搜索，直接已知URL）
    支持常见公开数据源，下载后校验格式。
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "*/*",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        if resp.status_code == 200 and len(resp.content) > 500:
            with open(save_path, 'wb') as f:
                f.write(resp.content)
            # 格式校验
            if expected_format:
                is_valid, reason = validate_file_content(save_path, expected_format)
                if not is_valid:
                    os.remove(save_path)
                    return False, f"格式校验失败: {reason}"
            return True, len(resp.content)
        return False, f"HTTP {resp.status_code}, size={len(resp.content)}"
    except Exception as e:
        return False, str(e)[:80]


def find_download_urls(topic, file_types=None, max_per_type=3):
    """
    多角度搜索真实下载链接（域名分散版）
    对每个文件类型生成3个不同角度的搜索词，应用域名去重
    """
    if file_types is None:
        file_types = ["pdf", "xlsx", "csv"]

    visited = load_visited_domains()
    all_urls = []

    for ft in file_types:
        # 生成3个角度的搜索词
        queries = generate_multi_angle_queries(topic, ft)
        for qi, query in enumerate(queries):
            angle_label = ["EN/学术", "研究报告", "行业数据"][min(qi, 2)]
            results = search_real_files(query, ft, max_per_type)
            for r in results:
                r["target_format"] = ft
                r["搜索角度"] = angle_label
                r["搜索词"] = query
                all_urls.append(r)
            time.sleep(0.8)

    # 按域名多样性排序+去重：未访问过的域名优先，每域名最多2个
    visited_set = set(visited)
    fresh = [u for u in all_urls if extract_domain(u.get("url", "")) not in visited_set]
    used = [u for u in all_urls if extract_domain(u.get("url", "")) in visited_set]
    domain_count = {}
    deduped = []
    for u in fresh + used:
        domain = extract_domain(u.get("url", ""))
        domain_count[domain] = domain_count.get(domain, 0) + 1
        if domain_count[domain] <= 2:
            deduped.append(u)

    return deduped[:max_per_type * len(file_types) * 2]


# ============================================================
# 文件格式校验
# ============================================================
def validate_file_content(file_path, expected_format):
    """
    校验下载的文件是否真的是目标格式，而非HTML伪装。
    返回: (is_valid: bool, reason: str)
    """
    if not os.path.exists(file_path):
        return False, "文件不存在"

    size = os.path.getsize(file_path)
    if size < 500:
        return False, f"文件过小({size}bytes)"

    with open(file_path, 'rb') as f:
        header = f.read(20)

    fmt = expected_format.lower() if expected_format else ''

    # PDF: 必须以 %PDF- 开头
    if fmt == 'pdf':
        if header[:5] == b'%PDF-':
            return True, f"真实PDF ({size//1024}KB)"
        elif b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower() or b'<HTML' in header[:10]:
            return False, f"HTML页面伪装成PDF，拒绝！来源可能是网页而非文件直链"
        else:
            return False, f"非PDF格式，文件头: {header[:20]}"

    # XLSX/DOCX: ZIP格式(PK开头)
    if fmt in ('xlsx', 'docx', 'xlsm', 'pptx'):
        if header[:2] == b'PK':
            return True, f"真实ZIP/{fmt.upper()} ({size//1024}KB)"
        elif b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
            return False, f"HTML页面伪装成{fmt.upper()}，拒绝！"
        else:
            return False, f"非{fmt.upper()}格式，文件头: {header[:20]}"

    # CSV: 应该是纯文本，不能是HTML
    if fmt == 'csv':
        if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
            return False, f"HTML页面伪装成CSV，拒绝！"
        # CSV可以是纯文本，通过基本检查即可
        return True, f"文本文件 ({size//1024}KB)"

    # JSON: 应该看起来像JSON
    if fmt == 'json':
        if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
            return False, f"HTML页面伪装成JSON，拒绝！"
        return True, f"文本文件 ({size//1024}KB)"

    # HTML本身
    if fmt == 'html':
        return True, f"HTML文件 ({size//1024}KB)"

    # 通用检查：拒绝明显的HTML
    if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower() or b'<HTML' in header[:10]:
        return False, f"HTML页面伪装成{fmt or '未知格式'}，拒绝！"

    return True, f"格式未深度校验 ({size//1024}KB)"


# ============================================================
# v3.2: 附件内容提取 — 下载后读取实际内容
# ============================================================
def _assess_content_quality(content, fmt):
    """评估提取内容的质量"""
    if not content or len(content.strip()) < 100:
        return "弱附件(<100字实质内容)"
    if len(content.strip()) < 200:
        return "偏弱(100-200字)"
    # HTML首页检测：大量导航链接
    if fmt in ("html", "htm"):
        lines = [l.strip() for l in content.splitlines() if l.strip()]
        nav_ratio = sum(1 for l in lines if len(l) < 30 and ("首页" in l or "导航" in l or "登录" in l)) / max(len(lines), 1)
        if nav_ratio > 0.3:
            return "首页占位(导航链接为主，建议替换为具体内容页)"
    return "正常"


def read_attachment_content(file_path, fmt):
    """
    读取下载的附件实际内容，返回文本摘要。
    支持: PDF(pypdf), HTML(BeautifulSoup), TXT/CSV/JSON/MD(直接读取), XLSX(openpyxl)
    返回: {"content_preview": "...", "extraction_method": "...", "char_count": N, "quality": "..."}
    """
    """
    读取下载的附件实际内容，返回文本摘要。
    支持: PDF(PyPDF2), HTML(BeautifulSoup), TXT/CSV/JSON/MD(直接读取), XLSX(openpyxl)
    返回: {"content_preview": "...", "extraction_method": "...", "char_count": N}
    """
    if not file_path or not os.path.exists(file_path):
        return {"content_preview": "", "extraction_method": "文件不存在", "char_count": 0}

    max_chars = 2000
    fmt_lower = (fmt or "").lower()

    try:
        # === PDF: 使用 pypdf ===
        if fmt_lower == "pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(file_path)
                text_parts = []
                total_chars = 0
                for page in reader.pages[:3]:  # 只读前3页
                    page_text = page.extract_text() or ""
                    text_parts.append(page_text)
                    total_chars += len(page_text)
                    if total_chars >= max_chars:
                        break
                content = "\n".join(text_parts)[:max_chars]
                return {
                    "content_preview": content,
                    "extraction_method": f"pypdf(前{min(3, len(reader.pages))}页)",
                    "char_count": len(content),
                }
            except ImportError:
                return {"content_preview": "", "extraction_method": "pypdf未安装", "char_count": 0}
            except Exception as e:
                return {"content_preview": "", "extraction_method": f"PDF读取失败:{str(e)[:50]}", "char_count": 0}

        # === HTML: 使用 BeautifulSoup ===
        if fmt_lower in ("html", "htm"):
            try:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    html_content = f.read()
                soup = BeautifulSoup(html_content, "html.parser")
                # 移除 script/style 标签
                for tag in soup(["script", "style", "nav", "footer", "header"]):
                    tag.decompose()
                text = soup.get_text()
                # 清理多余空白
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                content = "\n".join(lines)[:max_chars]
                return {
                    "content_preview": content,
                    "extraction_method": "BeautifulSoup(去标签)",
                    "char_count": len(content),
                }
            except Exception as e:
                return {"content_preview": "", "extraction_method": f"HTML解析失败:{str(e)[:50]}", "char_count": 0}

        # === XLSX: 使用 openpyxl ===
        if fmt_lower in ("xlsx", "xlsm"):
            try:
                from openpyxl import load_workbook
                wb = load_workbook(file_path, read_only=True, data_only=True)
                ws = wb.active
                rows = []
                total_chars = 0
                for row in ws.iter_rows(values_only=True, max_row=30):
                    row_text = " | ".join(str(c) for c in row if c is not None)
                    if row_text.strip():
                        rows.append(row_text)
                        total_chars += len(row_text)
                        if total_chars >= max_chars:
                            break
                wb.close()
                content = "\n".join(rows)[:max_chars]
                return {
                    "content_preview": content,
                    "extraction_method": f"openpyxl(前{len(rows)}行)",
                    "char_count": len(content),
                }
            except ImportError:
                return {"content_preview": "", "extraction_method": "openpyxl未安装", "char_count": 0}
            except Exception as e:
                return {"content_preview": "", "extraction_method": f"XLSX读取失败:{str(e)[:50]}", "char_count": 0}

        # === CSV/JSON/TXT/MD/LOG: 直接文本读取 ===
        if fmt_lower in ("csv", "json", "txt", "md", "log"):
            try:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(max_chars)
                quality = _assess_content_quality(content, fmt_lower)
                return {
                    "content_preview": content,
                    "extraction_method": "直接文本读取",
                    "char_count": len(content),
                }
            except Exception as e:
                return {"content_preview": "", "extraction_method": f"文本读取失败:{str(e)[:50]}", "char_count": 0}

        # === 其他格式: 尝试当文本读 ===
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(max_chars)
            quality = _assess_content_quality(content, fmt_lower)
            return {
                "content_preview": content,
                "extraction_method": f"通用文本读取({fmt_lower})",
                "char_count": len(content),
            }
        except Exception:
            return {"content_preview": "", "extraction_method": f"无法读取格式:{fmt_lower}", "char_count": 0}

    except Exception as e:
        return {"content_preview": "", "extraction_method": f"异常:{str(e)[:80]}", "char_count": 0}


def assess_download_quality(file_path, source_url, fmt):
    """
    ═══════════════════════════════════════════════════════════════
    死命令：附件质量门禁 — 不通过禁止入库/使用
    ═══════════════════════════════════════════════════════════════
    考核维度：
    1. 来源真实性（source_url必须存在且非空）
    2. 文件完整性（大小≥1KB，格式头正确）
    3. 内容可提取性（能提取到实质内容）
    4. 内容充实度（提取字数）
    5. 非HTML伪装

    Returns:
        (passed: bool, quality_info: dict)
    """
    quality_info = {
        "score": 0,
        "passed": False,
        "reasons": [],
        "content_summary": "",
    }

    if not source_url or not source_url.strip():
        quality_info["reasons"].append("[硬拒绝] 来源URL为空，不可追溯")
        return False, quality_info

    if not os.path.exists(file_path):
        quality_info["reasons"].append("[硬拒绝] 文件不存在")
        return False, quality_info

    size = os.path.getsize(file_path)
    if size < 1024:
        quality_info["reasons"].append(f"[硬拒绝] 文件过小({size}byte)")
        return False, quality_info

    # 检查文件头，拒绝HTML伪装
    with open(file_path, "rb") as f:
        header = f.read(20)
    fmt_lower = (fmt or "").lower()
    if fmt_lower == "pdf" and not header.startswith(b"%PDF"):
        quality_info["reasons"].append("[硬拒绝] PDF文件头不正确")
        return False, quality_info
    # HTML格式本身以<html开头，不拒绝
    if fmt_lower not in ("html", "htm"):
        if b"<html" in header[:15].lower() or b"<!doctype" in header[:15].lower():
            quality_info["reasons"].append("[硬拒绝] HTML伪装")
            return False, quality_info

    # 读取内容，评估质量
    content_info = read_attachment_content(file_path, fmt)
    char_count = content_info.get("char_count", 0)
    content_preview = content_info.get("content_preview", "")
    extraction_method = content_info.get("extraction_method", "")

    score = 0
    # 内容充实度 (0-40)
    if char_count > 5000:
        score += 40
    elif char_count > 1000:
        score += 30
    elif char_count > 500:
        score += 20
    elif char_count > 200:
        score += 10
    else:
        quality_info["reasons"].append(f"[拒绝] 内容过少({char_count}字)，无法支撑题目")
        return False, quality_info

    # 文件大小合理性 (0-30)
    if size > 500000:
        score += 30
    elif size > 50000:
        score += 20
    else:
        score += 10

    # 来源权威性 (0-30)
    from urllib.parse import urlparse
    domain = urlparse(source_url).netloc
    if any(d in domain for d in [".gov.cn", ".edu.cn", ".org.cn"]):
        score += 30
    elif domain:
        score += 15

    passed = score >= 60
    quality_info["score"] = score
    quality_info["passed"] = passed
    quality_info["reasons"].append(f"质量评分{score}/100 (内容{char_count}字, {extraction_method})")
    quality_info["content_summary"] = content_preview[:300] if content_preview else ""

    return passed, quality_info


def reset_foreign_attachment_count():
    """重置外国附件计数器（每批次开始时调用）"""
    global _FOREIGN_ATTACHMENT_COUNT
    _FOREIGN_ATTACHMENT_COUNT = 0


def is_foreign_attachment(domain, title, snippet):
    """
    判断是否为外国/纯英文附件。
    条件：域名非.cn + (标题无中文 或 含英文标识词)
    """
    # 国内域名 → 不是外国附件
    if any(domain.endswith(s) for s in [".cn", ".com.cn", ".gov.cn", ".edu.cn", ".org.cn", ".ac.cn"]):
        return False

    title_snippet = (title or "") + " " + (snippet or "")

    # 检测是否有中文字符
    has_chinese = any("一" <= c <= "鿿" or "㐀" <= c <= "䶿" for c in title_snippet)

    if has_chinese:
        return False  # 有中文字符 → 不是纯外国附件

    # 无中文字符 + 非国内域名 → 判定为外国附件
    return True


# ============================================================
# 真实文件下载
# ============================================================
def download_file(url, save_path, timeout=30, expected_format=None):
    """
    下载文件到指定路径，返回 (成功, 消息, 真实文件名)。
    expected_format: 如 'pdf', 'xlsx'，用于下载后校验文件真实性。
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True)

        if resp.status_code == 200:
            content_length = len(resp.content)

            # 跳过太小的文件（可能是错误页面）
            if content_length < 500:
                return False, f"文件过小({content_length}bytes)，可能是错误页面", ""

            # 从Content-Disposition头提取真实文件名
            real_filename = ""
            cd = resp.headers.get("Content-Disposition", "")
            if cd:
                import re as re_cd
                fname_match = re_cd.findall(r'filename\*?=(?:UTF-8\'\')?"?([^";\s]+)', cd)
                if fname_match:
                    from urllib.parse import unquote
                    real_filename = unquote(fname_match[0])

            # 先保存临时文件
            with open(save_path, 'wb') as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)

            # 格式校验：拒绝HTML伪装
            if expected_format:
                is_valid, reason = validate_file_content(save_path, expected_format)
                if not is_valid:
                    os.remove(save_path)
                    return False, f"格式校验失败: {reason}", real_filename

            return True, f"下载成功 ({content_length}bytes)", real_filename
        else:
            return False, f"HTTP {resp.status_code}", ""

    except requests.Timeout:
        return False, "超时", ""
    except Exception as e:
        return False, str(e)[:100], ""


def download_attachment_from_url(result, task_folder, preferred_filename=None):
    """
    尝试下载搜索到的文件
    """
    url = result.get("url", "")
    if not url or not url.startswith("http"):
        return None

    # 生成文件名
    ext = result.get("target_format", "pdf")
    if preferred_filename:
        filename = preferred_filename
    else:
        # 从URL提取或生成
        url_name = url.split("/")[-1].split("?")[0]
        if url_name and len(url_name) < 80 and "." in url_name:
            filename = url_name
        else:
            safe_title = result.get("title", "download")[:50].replace("/", "_").replace(" ", "_")
            filename = f"{safe_title}.{ext}"

    save_path = os.path.join(task_folder, filename)

    success, msg, real_fname = download_file(url, save_path, expected_format=ext)
    if success:
        # 用真实文件名重命名
        if real_fname:
            new_path = os.path.join(task_folder, real_fname)
            try:
                os.rename(save_path, new_path)
                save_path = new_path
                filename = real_fname
            except:
                pass

        # ═══════════════════════════════════════════════════════════
        # 死命令：附件质量门禁 — 内容质量不达标则拒绝入库
        # ═══════════════════════════════════════════════════════════
        quality_passed, quality_info = assess_download_quality(save_path, url, ext)
        if not quality_passed:
            try:
                os.remove(save_path)
            except:
                pass
            reasons = "; ".join(quality_info.get("reasons", []))
            print(f"      [QUALITY-REJECT] {filename[:50]}: {reasons}")
            return {
                "文件名": filename,
                "路径": None,
                "格式": ext,
                "来源URL": url,
                "来源标题": result.get("title", ""),
                "下载状态": f"质量考核未通过: {reasons[:100]}",
                "质量评分": quality_info.get("score", 0),
            }
        else:
            print(f"      [QUALITY-PASS] {quality_info.get('score', 0)}/100", end=" ")

        # 提取来源域名，辅助判断附件真实内容
        source_domain = extract_domain(url)
        source_snippet = result.get("snippet", result.get("title", ""))
        # 读取内容生成摘要
        content_info = read_attachment_content(save_path, ext)
        content_preview = content_info.get("content_preview", "")[:300]
        content_chars = content_info.get("char_count", 0)
        quality_score = quality_info.get("score", 0)

        return {
            "文件名": filename,
            "路径": save_path,
            "格式": ext,
            "来源URL": url,
            "来源域名": source_domain,
            "来源标题": result.get("title", ""),
            "来源摘要": source_snippet[:200] if source_snippet else "",
            "内容摘要": content_preview,
            "内容字数": content_chars,
            "质量评分": quality_score,
            "下载状态": "成功",
        }
    else:
        # 返回失败记录
        return {
            "文件名": filename,
            "路径": None,
            "格式": ext,
            "来源URL": url,
            "来源标题": result.get("title", ""),
            "下载状态": f"失败: {msg}",
        }


# ============================================================
# 附件规划 + 搜索
# ============================================================
def plan_attachments(topic, n_attachments=None, task_type=None):
    """
    规划附件 - 仅生成搜索计划，不创建任何假数据
    """
    is_l1 = task_type and "L1" in task_type

    if n_attachments is None:
        if is_l1:
            if random.random() < 0.40:
                return []
            n_attachments = random.randint(1, 2)
        else:
            n_attachments = random.randint(4, 7)

    if n_attachments == 0:
        return []

    # L1: 简单格式分配
    if is_l1:
        formats = random.choices(["pdf", "csv", "xlsx", "json", "html"], k=n_attachments)
    else:
        # L2: 按比例分配
        n_pdf = max(1, int(n_attachments * 0.28))
        n_excel = max(1, int(n_attachments * 0.27))
        n_json_log = max(1, int(n_attachments * 0.17))
        n_html = max(1, int(n_attachments * 0.15))
        n_other = n_attachments - n_pdf - n_excel - n_json_log - n_html

        formats = (
            ["pdf"] * n_pdf +
            (["xlsx"] * (n_excel // 2) + ["csv"] * (n_excel - n_excel // 2)) +
            (["json"] * (n_json_log // 2) + ["log"] * (n_json_log - n_json_log // 2)) +
            ["html"] * n_html
        )
        other_formats = [f for f in ATTACHMENT_FORMATS if f not in ("pdf", "xlsx", "csv", "json", "log", "html")]
        formats.extend(random.choices(other_formats, k=max(0, n_other)))
        random.shuffle(formats)

    cat1 = topic.get('一级目录', '')
    cat2 = topic.get('二级目录', '')
    cat3 = topic.get('三级目录', '')

    # 使用LLM生成针对真实数据源的搜索计划
    topic_info = f"""你是数据搜索专家。为题目规划真实附件的搜索获取方案。

## 题目信息
- 领域：{cat1} > {cat2} > {cat3}
- 场景：{topic.get('场景描述', '')[:200]}
- 任务类型：{topic.get('核心任务类型', '')}

## 核心铁律
1. **搜索关键词必须是真实可搜索的行业术语**：不要用分类标签（如"动效反馈与错误状态处理"）当搜索词，要转换为实际行业术语（如"游戏行业""Unity渲染""数据合规"等）
2. **目标文件必须是真实存在的**：搜索你知道真实存在的政府/学术/行业报告和数据
3. **严禁编造数据**：不能生成假数据文件
4. **来源必须可查**：每个附件给出具体的搜索关键词和预期来源

## 搜索关键词设计原则
- 用真实的行业名称+年份+文件类型（如"中国游戏产业报告 2026 pdf"）
- 用真实的政策文件名称（如"数据出境安全评估办法 pdf"）
- 用真实的学术研究主题（如"非酒精性脂肪肝 GLP-1 临床试验 2025 pdf"）
- 禁止使用抽象的题目分类标签作为搜索词

## 附件搜索计划（{n_attachments}个，格式：{', '.join(formats)}）
优先搜索来源：
- PDF：政府官网、学术数据库、行业研究机构发布的真实报告
- Excel/CSV：统计局、交易所、国际组织公开数据集
- JSON：政府开放数据API、学术数据集
- HTML：官方网站政策页面、行业报告网页版

## 输出JSON数组
[
  {{{{
    "搜索关键词": "具体的搜索查询词（必须是真实行业术语+年份，不是分类标签）",
    "期望文件名": "真实文件名_年份.ext",
    "目标格式": "pdf/xlsx/csv等",
    "预期来源类型": "政府报告/学术论文/行业白皮书/统计年鉴/公司年报",
    "预期来源机构": "如国家统计局/McKinsey/WHO/中国证监会等",
    "备选搜索词": "备选搜索关键词"
  }}}},
  ...
]"""

    user_prompt = f"为这道题规划{n_attachments}个真实附件搜索方案，禁止编造数据。"

    try:
        result = client.chat(topic_info, user_prompt, temperature=0.7, max_tokens=4000, json_mode=True)
        if isinstance(result, list):
            plans = result
        elif isinstance(result, dict):
            plans = result.get("attachments", result.get("附件", [result]))
            if isinstance(plans, dict):
                plans = [plans]
        else:
            plans = []
        return plans[:n_attachments]
    except Exception as e:
        print(f"    [WARN] 搜索计划生成失败: {e}")
        return _fallback_search_plan(topic, n_attachments, formats)


def _fallback_search_plan(topic, n, formats):
    """降级搜索计划"""
    cat1 = topic.get('一级目录', '')
    cat3 = topic.get('三级目录', '')
    year = datetime.now().year

    gov_sites = "site:gov.cn" if "中国" in cat1 or "政务" in cat1 else ""
    plans = []
    for i, fmt in enumerate(formats[:n]):
        query = f"{cat3} 报告 数据 {year} {gov_sites}"
        plans.append({
            "搜索关键词": query,
            "期望文件名": f"{cat3}_{year}_{i+1}.{fmt}",
            "目标格式": fmt,
            "预期来源类型": "公开报告",
            "预期来源机构": "",
            "备选搜索词": f"{cat3} {year} statistics data",
        })
    return plans


# ============================================================
# v3 附件先行：按分类域搜索真实附件
# ============================================================
def search_attachments_for_category(category_name, category_二级=None, n_target=1):
    """
    Phase 1 (v3): 在指定分类域中搜索真实PDF，不依赖预先生成的题目场景。

    使用 CATEGORY_SEARCH_DOMAINS 中的专属搜索词，
    保证搜到的文件与该业务领域天然相关。

    Returns: list of attachment metadata dicts
    """
    global _FOREIGN_ATTACHMENT_COUNT

    domain_config = CATEGORY_SEARCH_DOMAINS.get(category_name)
    if not domain_config:
        print(f"    [WARN] 未找到分类'{category_name}'的搜索域配置，使用fallback")
        domain_config = {
            "search_terms_cn": [f"{category_name} 行业报告"],
            "search_terms_en": [f"{category_name} industry report"],
            "target_formats": ["pdf"],
            "preferred_sources": [],
        }

    results = []
    visited = load_visited_domains()

    # 已知被墙/锁地域的域名黑名单
    GEO_BLOCKED_DOMAINS = [
        "google.com", "pdf.marketpublishers.com", "slideshare.net",
        "scribd.com", "coursehero.com", "chegg.com", "bloomberg.com",
        "ft.com", "wsj.com", "nytimes.com",
    ]

    # 国内优先：中文搜索词在前，英文在后；优先用site:限定国内域名
    cn_terms = list(domain_config.get("search_terms_cn", []))
    en_terms = list(domain_config.get("search_terms_en", []))
    random.shuffle(cn_terms)
    random.shuffle(en_terms)

    # 为中文搜索词追加 site: 限定优先国内来源
    search_terms = []
    cn_sites = ["site:gov.cn", "site:edu.cn", "site:com.cn", "site:org.cn", "site:cn"]
    for term in cn_terms:
        search_terms.append(term)  # 原始词
        # 也尝试限定国内域名
        for site_filter in random.sample(cn_sites, 2):
            search_terms.append(f"{term} {site_filter}")
    search_terms += en_terms  # 英文放后面

    # 去重但保持中文优先顺序
    seen_terms = set()
    ordered_terms = []
    for t in search_terms:
        if t not in seen_terms:
            seen_terms.add(t)
            ordered_terms.append(t)
    search_terms = ordered_terms

    target_formats = domain_config.get("target_formats", ["pdf"])

    for search_query in search_terms:
        if len(results) >= n_target:
            break

        for fmt in target_formats:
            if len(results) >= n_target:
                break

            print(f"    [搜索] {search_query[:60]}... ({fmt})")
            search_results = search_real_files(search_query, fmt, max_results=4)

            if not search_results:
                continue

            # 域名去重
            filtered = []
            domain_count = {}
            for r in search_results:
                domain = extract_domain(r.get("url", ""))
                if not domain:
                    continue
                domain_count[domain] = domain_count.get(domain, 0) + 1
                if domain_count[domain] <= 2:
                    filtered.append(r)

            # 优先未访问域名
            fresh = [r for r in filtered if extract_domain(r.get("url", "")) not in visited]
            used = [r for r in filtered if extract_domain(r.get("url", "")) in visited]
            ordered = fresh + used

            for url_result in ordered:
                if len(results) >= n_target:
                    break

                url_result["target_format"] = fmt
                filename = url_result.get("url", "").split("/")[-1].split("?")[0]
                if not filename or len(filename) > 80 or "." not in filename:
                    safe_title = (url_result.get("title", "report") or "report")[:40]
                    filename = f"{safe_title.replace('/', '_').replace(' ', '_')}.{fmt}"

                save_path = os.path.join(BASE_DIR, "output", "_temp_dl", filename)
                os.makedirs(os.path.dirname(save_path), exist_ok=True)

                url = url_result.get("url", "")
                domain = extract_domain(url)

                # v3.2: 先用HEAD请求验证URL可达
                try:
                    head_resp = requests.head(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10, allow_redirects=True)
                    if head_resp.status_code >= 400:
                        print(f"      [SKIP] URL返回{head_resp.status_code}，不可达: {url[:60]}")
                        continue
                except Exception:
                    print(f"      [SKIP] URL不可达: {url[:60]}")
                    continue

                # 跳过已知被墙域名
                if any(gbd in domain for gbd in GEO_BLOCKED_DOMAINS):
                    print(f"      [SKIP] {domain} 可能被墙/锁地域，跳过")
                    continue

                # v3.1: 跳过媒体类域名
                if any(mbd in domain for mbd in MEDIA_BLOCKED_DOMAINS):
                    print(f"      [SKIP] {domain} 是媒体类来源，跳过")
                    continue

                # v3.2: 强化外国附件控制 — 每批次最多1个外国附件
                title = url_result.get("title", "") or ""
                snippet = url_result.get("snippet", "") or ""
                if is_foreign_attachment(domain, title, snippet):
                    if _FOREIGN_ATTACHMENT_COUNT >= _MAX_FOREIGN_ATTACHMENTS:
                        print(f"      [SKIP] {filename[:30]} 外国附件(已达上限{_MAX_FOREIGN_ATTACHMENTS}个)")
                        continue
                    # 标记为外国附件但允许通过（计数在下载成功后递增）
                
                success, msg, real_fname = download_file(url, save_path, expected_format=fmt)
                if success:
                    # 后校验：文件是否损坏/空/HTML伪装的PDF
                    if os.path.getsize(save_path) < 1000:
                        os.remove(save_path)
                        print(f"      [SKIP] {filename[:30]} 文件过小(可能损坏)")
                        continue

                    # v3.2: 用真实文件名重命名
                    if real_fname:
                        new_path = os.path.join(os.path.dirname(save_path), real_fname)
                        try:
                            os.rename(save_path, new_path)
                            save_path = new_path
                            filename = real_fname
                            print(f"      [NAME] 真实文件名: {real_fname[:60]}")
                        except Exception:
                            pass

                    # v3.2: 读取附件实际内容
                    content_info = read_attachment_content(save_path, fmt)
                    content_preview = content_info.get("content_preview", "")
                    extraction_method = content_info.get("extraction_method", "?")
                    char_count = content_info.get("char_count", 0)
                    print(f"      [CONTENT] 提取{char_count}字 ({extraction_method})")

                    # v3.3: 如果没有真实文件名，用搜索标题或内容生成有意义的名字
                    if not real_fname:
                        title = url_result.get("title", "") or ""
                        # 尝试从搜索标题提取有意义的部分
                        meaningful = ""
                        if title and len(title) > 5:
                            # 清理标题：去掉网站名后缀、特殊字符
                            import re as _re
                            meaningful = _re.sub(r'[\\/:*?"<>|]', '', title)[:60].strip()
                            # 去掉常见后缀
                            for suffix in [' - ', ' | ', ' _ ', '——']:
                                if suffix in meaningful:
                                    meaningful = meaningful.split(suffix)[0]
                        if not meaningful:
                            # 从内容摘要提取第一句作为文件名
                            first_line = content_preview.split('\n')[0].strip() if content_preview else ''
                            meaningful = first_line[:60] if first_line else 'document'
                        if meaningful and len(meaningful) > 3:
                            new_name = f"{meaningful}.{fmt}"
                            new_path = os.path.join(os.path.dirname(save_path), new_name)
                            try:
                                os.rename(save_path, new_path)
                                save_path = new_path
                                filename = new_name
                                print(f"      [NAME] 生成文件名: {new_name[:60]}")
                            except Exception:
                                pass  # 保持原名
                    content_info = read_attachment_content(save_path, fmt)
                    content_preview = content_info.get("content_preview", "")
                    extraction_method = content_info.get("extraction_method", "?")
                    char_count = content_info.get("char_count", 0)
                    print(f"      [CONTENT] 提取{char_count}字 ({extraction_method})")

                    # 判断是否为外国附件并计数
                    title = url_result.get("title", "") or ""
                    snippet = url_result.get("snippet", "") or ""
                    is_foreign = is_foreign_attachment(domain, title, snippet)
                    if is_foreign:
                        _FOREIGN_ATTACHMENT_COUNT += 1
                        print(f"      [FOREIGN] 外国附件 #{_FOREIGN_ATTACHMENT_COUNT}/{_MAX_FOREIGN_ATTACHMENTS}")

                    results.append({
                        "文件名": filename,
                        "路径": save_path,
                        "格式": fmt,
                        "来源URL": url,
                        "来源域名": domain,
                        "来源标题": title,
                        "来源摘要": snippet[:200],
                        "下载状态": "成功",
                        "category_context": category_name,
                        "内容摘要": content_preview[:300],
                        "内容提取方式": extraction_method,
                        "内容字数": char_count,
                        "是否外国附件": is_foreign,
                    })
                    if domain and domain not in visited:
                        visited.append(domain)
                    print(f"      [OK] {filename[:50]} ← {domain}")
                else:
                    print(f"      [SKIP] {filename[:40]} 下载失败: {msg[:50]}")

                time.sleep(0.5)

    # 如果所有搜索都失败，至少返回一个需手动下载的记录
    if not results and n_target > 0:
        results.append({
            "文件名": f"{category_name}_placeholder.pdf",
            "路径": None,
            "格式": "pdf",
            "来源URL": "",
            "来源域名": "",
            "来源标题": f"需手动搜索: {category_name} 相关报告",
            "来源摘要": "",
            "下载状态": "需手动下载",
            "category_context": category_name,
        })

    save_visited_domains(visited)
    downloaded = sum(1 for r in results if r.get("下载状态") == "成功")
    print(f"    [SUMMARY] {category_name}: {downloaded}/{len(results)} 成功下载 (目标{n_target})")

    return results[:n_target]


# ============================================================
# 主入口：搜索并下载真实附件
# ============================================================
def generate_all_attachments(topic, task_folder, n_attachments=None, task_type=None):
    """
    真实网络搜索下载附件 — L1/L2通用
    流程：规划搜索 → 多角度DDGS搜索 → 下载真实文件 → visited_domains更新
    注：附件池已废弃，所有附件均通过DDGS真实搜索获取
    """
    is_l1 = task_type and "L1" in task_type
    ensure_dirs(task_folder)

    # n_attachments=0 时直接返回空
    if n_attachments is not None and n_attachments <= 0 and task_type and "L1" in str(task_type):
        print(f"    [ATTACH] L1无附件模式，跳过搜索")
        return []

    # 规划搜索方案
    plans = plan_attachments(topic, n_attachments, task_type)

    if not plans:
        if is_l1:
            print(f"    [ATTACH] L1无附件模式")
        return []

    print(f"\n  [ATTACH] 真实搜索模式（{'L1' if is_l1 else 'L2'}，{len(plans)}个）...")

    # 搜索并下载真实文件
    results = []
    for i, plan in enumerate(plans):
        target_fmt = plan.get("目标格式", plan.get("格式", "pdf"))
        search_query = plan.get("搜索关键词", f"{topic.get('三级目录', '')} 报告 {datetime.now().year}")
        desired_name = plan.get("期望文件名", f"file_{i}.{target_fmt}")

        print(f"    [{i+1}/{len(plans)}] 搜索: {search_query[:80]}... ({target_fmt})")

        # 多角度搜索真实URL（generate_multi_angle_queries自动生成3个角度：EN/学术+研究报告+行业数据）
        found_urls = find_download_urls(topic, [target_fmt], max_per_type=3)

        if not found_urls:
            print(f"      [WARN] 多角度搜索均未找到{target_fmt}结果，跳过")

        downloaded = False
        if found_urls:
            for url_result in found_urls:
                result = download_attachment_from_url(url_result, task_folder)
                if result and result.get("下载状态") == "成功":
                    result["搜索关键词"] = search_query
                    result["预期来源类型"] = plan.get("预期来源类型", "")
                    result["预期来源机构"] = plan.get("预期来源机构", "")
                    results.append(result)
                    print(f"      [OK] {result['文件名']} ← {result['来源URL'][:100]}")
                    downloaded = True
                    break
                time.sleep(0.3)

        if not downloaded:
            best_url = found_urls[0].get("url", "") if found_urls else ""
            # 从搜索结果标题获取有意义的文件名
            fallback_title = ""
            if found_urls:
                for url_result in found_urls:
                    fallback_title = (url_result.get("title", "") or "").strip()
                    if fallback_title:
                        break
            fallback_name = fallback_title[:50].replace("/", "_").replace(" ", "_") or desired_name
            if fallback_name and "." not in fallback_name:
                fallback_name = f"{fallback_name}.{target_fmt}"
            results.append({
                "文件名": fallback_name,
                "路径": None,
                "格式": target_fmt,
                "来源URL": best_url,
                "来源标题": found_urls[0].get("title", "") if found_urls else "",
                "搜索关键词": search_query,
                "预期来源类型": plan.get("预期来源类型", ""),
                "预期来源机构": plan.get("预期来源机构", ""),
                "下载状态": "需手动下载" if best_url else "未找到（需人工搜索补充）",
            })
            if best_url:
                print(f"      [WARN] 需手动下载: {best_url[:100]}")
            else:
                print(f"      [FAIL] 未找到可下载链接，需人工补充")

        time.sleep(1)

    # 3. 保存附件来源清单
    source_path = os.path.join(task_folder, "附件来源清单.json")
    sources = [{
        "文件名": r["文件名"],
        "来源URL": r.get("来源URL", ""),
        "搜索关键词": r.get("搜索关键词", ""),
        "下载状态": r.get("下载状态", ""),
        "预期来源机构": r.get("预期来源机构", ""),
    } for r in results]
    with open(source_path, 'w', encoding='utf-8') as f:
        json.dump(sources, f, ensure_ascii=False, indent=2)

    # 4. 更新 visited_domains.json（用于反同质化）
    visited = load_visited_domains()
    for r in results:
        domain = extract_domain(r.get("来源URL", ""))
        if domain and domain not in visited:
            visited.append(domain)
    save_visited_domains(visited)
    print(f"    [DOMAIN] visited_domains更新: {len(visited)}个唯一域名")

    downloaded = sum(1 for r in results if r.get("下载状态") == "成功")
    print(f"    [SUMMARY] {downloaded}/{len(results)} 成功下载")

    return results


