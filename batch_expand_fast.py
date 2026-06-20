#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量快速扩充附件池 v2 — 并发搜索+下载
使用 ThreadPoolExecutor 并行处理多个搜索查询，大幅提升效率
每个分类独立搜索，不依赖顺序执行

用法: python batch_expand_fast.py [--rounds 3] [--workers 5]
"""

import os, sys, json, re, time, hashlib, random
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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

BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
POOL_DIR = os.path.join(BASE_DIR, "attachments_pool")
HISTORY_DIR = os.path.join(BASE_DIR, "data", "attachment_history")
REGISTRY_PATH = os.path.join(HISTORY_DIR, "pool_registry.json")
os.makedirs(HISTORY_DIR, exist_ok=True)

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

CATEGORY_DIRS = [
    "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
    "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
]

# ============================================================
# PDF搜索查询池（大规模）
# ============================================================
PDF_QUERY_POOL = [
    # 政府报告
    "site:gov.cn 发展 报告 pdf", "site:gov.cn 工作 报告 pdf",
    "site:gov.cn 统计 公报 pdf", "site:gov.cn 白皮书 pdf",
    "site:gov.cn 规划 纲要 pdf", "site:gov.cn 年度 报告 pdf",
    "site:gov.cn 政策 解读 pdf", "site:gov.cn 调研 报告 pdf",
    "site:gov.cn 研究 报告 pdf", "site:gov.cn 评估 报告 pdf",
    "site:gov.cn 数据 分析 pdf", "site:gov.cn 产业 报告 pdf",
    # 统计局
    "site:stats.gov.cn 统计 年报 pdf", "site:stats.gov.cn 普查 公报 pdf",
    "site:stats.gov.cn 数据 分析 pdf", "site:stats.gov.cn 经济 分析 pdf",
    "site:stats.gov.cn 社会 统计 pdf", "site:stats.gov.cn 行业 统计 pdf",
    "site:stats.gov.cn 年度 数据 pdf", "site:stats.gov.cn 综合 统计 pdf",
    # 财政部
    "site:mof.gov.cn 财政 报告 pdf", "site:mof.gov.cn 预算 报告 pdf",
    "site:mof.gov.cn 财政 数据 pdf", "site:mof.gov.cn 税收 政策 pdf",
    "site:mof.gov.cn 金融 报告 pdf", "site:mof.gov.cn 会计 准则 pdf",
    # 商务部
    "site:mofcom.gov.cn 商务 报告 pdf", "site:mofcom.gov.cn 贸易 数据 pdf",
    "site:mofcom.gov.cn 电商 报告 pdf", "site:mofcom.gov.cn 投资 报告 pdf",
    "site:mofcom.gov.cn 外贸 报告 pdf", "site:mofcom.gov.cn 政策 文件 pdf",
    # 工信部
    "site:miit.gov.cn 工业 报告 pdf", "site:miit.gov.cn 软件 业 统计 pdf",
    "site:miit.gov.cn 通信 业 报告 pdf", "site:miit.gov.cn 制造 业 报告 pdf",
    "site:miit.gov.cn 信息 化 报告 pdf", "site:miit.gov.cn 中小 企业 报告 pdf",
    # 教育部
    "site:moe.gov.cn 教育 统计 pdf", "site:moe.gov.cn 教育 报告 pdf",
    "site:moe.gov.cn 高等 教育 pdf", "site:moe.gov.cn 职业 教育 pdf",
    "site:moe.gov.cn 学校 数据 pdf", "site:moe.gov.cn 教育 经费 pdf",
    # 科技部
    "site:most.gov.cn 科技 报告 pdf", "site:most.gov.cn 科研 项目 pdf",
    "site:most.gov.cn 创新 报告 pdf", "site:most.gov.cn 高新 技术 pdf",
    # 人民银行
    "site:pbc.gov.cn 货币 政策 报告 pdf", "site:pbc.gov.cn 金融 稳定 报告 pdf",
    "site:pbc.gov.cn 金融 数据 pdf", "site:pbc.gov.cn 支付 体系 pdf",
    "site:pbc.gov.cn 宏观 审慎 pdf", "site:pbc.gov.cn 数字 货币 pdf",
    # 证监会
    "site:csrc.gov.cn 证券 报告 pdf", "site:csrc.gov.cn 上市 公司 报告 pdf",
    "site:csrc.gov.cn 基金 监管 pdf", "site:csrc.gov.cn 期货 市场 pdf",
    # 银保监会/金融监管总局
    "site:cbirc.gov.cn 银行 报告 pdf", "site:cbirc.gov.cn 保险 报告 pdf",
    "site:cbirc.gov.cn 金融 监管 pdf", "site:cbirc.gov.cn 风险 管理 pdf",
    # 发改委
    "site:ndrc.gov.cn 发展 规划 pdf", "site:ndrc.gov.cn 产业 政策 pdf",
    "site:ndrc.gov.cn 价格 监测 pdf", "site:ndrc.gov.cn 区域 经济 pdf",
    # 国资委
    "site:sasac.gov.cn 国企 报告 pdf", "site:sasac.gov.cn 国资 监管 pdf",
    "site:sasac.gov.cn 央企 数据 pdf", "site:sasac.gov.cn 改革 报告 pdf",
    # 市场监管总局
    "site:samr.gov.cn 市场 监管 pdf", "site:samr.gov.cn 反垄断 报告 pdf",
    "site:samr.gov.cn 质量 报告 pdf", "site:samr.gov.cn 标准 化 pdf",
    # 生态环境部
    "site:mee.gov.cn 环境 报告 pdf", "site:mee.gov.cn 污染 防治 pdf",
    "site:mee.gov.cn 碳 排放 pdf", "site:mee.gov.cn 生态 保护 pdf",
    # 文旅部
    "site:mct.gov.cn 文化 产业 pdf", "site:mct.gov.cn 旅游 报告 pdf",
    "site:mct.gov.cn 文物 保护 pdf", "site:mct.gov.cn 艺术 发展 pdf",
    # 卫健委
    "site:nhc.gov.cn 卫生 报告 pdf", "site:nhc.gov.cn 医疗 服务 pdf",
    "site:nhc.gov.cn 公共 卫生 pdf", "site:nhc.gov.cn 健康 中国 pdf",
    # 人社部
    "site:mohrss.gov.cn 就业 报告 pdf", "site:mohrss.gov.cn 社保 数据 pdf",
    "site:mohrss.gov.cn 人才 报告 pdf", "site:mohrss.gov.cn 劳动 关系 pdf",
    # 住建部
    "site:mohurd.gov.cn 住房 报告 pdf", "site:mohurd.gov.cn 城市 建设 pdf",
    "site:mohurd.gov.cn 房地 产 pdf", "site:mohurd.gov.cn 城乡 规划 pdf",
    # 农业农村部
    "site:moa.gov.cn 农业 报告 pdf", "site:moa.gov.cn 农村 经济 pdf",
    "site:moa.gov.cn 粮食 安全 pdf", "site:moa.gov.cn 乡村 振兴 pdf",
    # 海关总署
    "site:customs.gov.cn 海关 数据 pdf", "site:customs.gov.cn 贸易 统计 pdf",
    "site:customs.gov.cn 进出 口 pdf", "site:customs.gov.cn 关税 政策 pdf",
    # 信通院
    "site:caict.ac.cn 研究 报告 pdf", "site:caict.ac.cn 白皮书 pdf",
    "site:caict.ac.cn 行业 报告 pdf", "site:caict.ac.cn 数字 经济 pdf",
    "site:caict.ac.cn AI 报告 pdf", "site:caict.ac.cn 5G 报告 pdf",
    "site:caict.ac.cn 云 计算 pdf", "site:caict.ac.cn 大 数据 pdf",
    "site:caict.ac.cn 物 联网 pdf", "site:caict.ac.cn 区块 链 pdf",
    # CNNIC
    "site:cnnic.net.cn 互联网 报告 pdf", "site:cnnic.net.cn 网民 数据 pdf",
    "site:cnnic.net.cn 网络 安全 pdf", "site:cnnic.net.cn 网络 支付 pdf",
    # 社科院
    "site:cass.cn 经济 报告 pdf", "site:cass.cn 社会 报告 pdf",
    "site:cass.cn 金融 报告 pdf", "site:cass.cn 国际 研究 pdf",
    # 国务院发展研究中心
    "site:drc.gov.cn 研究 报告 pdf", "site:drc.gov.cn 宏观 经济 pdf",
    "site:drc.gov.cn 产业 研究 pdf", "site:drc.gov.cn 改革 研究 pdf",
    # 教育部各大学
    "site:edu.cn 研究 报告 pdf", "site:edu.cn 学术 论文 pdf",
    "site:edu.cn 发展 报告 pdf", "site:edu.cn 研究 成果 pdf",
    # 学术PDF
    "中国 经济 研究 pdf site:edu.cn", "中国 金融 研究 pdf site:edu.cn",
    "中国 产业 研究 pdf site:edu.cn", "中国 社会 研究 pdf site:edu.cn",
    "中国 科技 研究 pdf site:edu.cn", "中国 法律 研究 pdf site:edu.cn",
    "中国 教育 研究 pdf site:edu.cn", "中国 医疗 研究 pdf site:edu.cn",
    "中国 文化 研究 pdf site:edu.cn", "中国 农业 研究 pdf site:edu.cn",
    "中国 环境 研究 pdf site:edu.cn", "中国 管理 研究 pdf site:edu.cn",
    # 综合性报告
    "中国 数字 经济 报告 pdf", "中国 平台 经济 报告 pdf",
    "中国 消费 市场 报告 pdf", "中国 产业 发展 报告 pdf",
    "中国 科技 创新 报告 pdf", "中国 金融 市场 报告 pdf",
    "中国 投资 市场 报告 pdf", "中国 贸易 发展 报告 pdf",
    "中国 区域 经济 报告 pdf", "中国 城市 发展 报告 pdf",
    "中国 农村 发展 报告 pdf", "中国 社会 治理 报告 pdf",
    # 白皮书系列
    "中国 白皮书 pdf", "中国 互联网 白皮书 pdf",
    "中国 AI 白皮书 pdf", "中国 数据 安全 白皮书 pdf",
    "中国 数字 贸易 白皮书 pdf", "中国 能源 白皮书 pdf",
    "中国 国防 白皮书 pdf", "中国 太空 白皮书 pdf",
    # 统计年鉴
    "中国 统计 年鉴 pdf", "中国 经济 年鉴 pdf",
    "中国 金融 年鉴 pdf", "中国 科技 年鉴 pdf",
    "中国 教育 年鉴 pdf", "中国 卫生 年鉴 pdf",
    "中国 环境 年鉴 pdf", "中国 农业 年鉴 pdf",
    # 国际视角
    "china economic report pdf site:worldbank.org",
    "china financial report pdf site:imf.org",
    "china development report pdf site:oecd.org",
    "china trade report pdf site:wto.org",
    "china digital economy pdf site:oecd.org",
    "china ai policy pdf site:oecd.org",
    "china carbon neutral pdf site:worldbank.org",
    "china health system pdf site:who.int",
]

HTML_QUERY_POOL = [
    "中国 行业 分析 报告 网页", "产品 对比 评测 网页",
    "中国 市场 研究 在线 报告", "企业 官网 产品 介绍 页面",
    "数据 可视化 页面 示例", "中国 科技 公司 产品 页面",
    "电商 平台 商品 详情 页", "政策 法规 原文 网页",
    "企业 社会 责任 报告 网页", "中国 政府 工作 报告 全文",
    "SaaS 产品 定价 页面", "APP 产品 介绍 页面 示例",
    "中国 城市 介绍 网页 模板", "行业 知识 库 在线 文档",
    "中国 经济 分析 网页", "中国 金融 市场 网页",
    "中国 产业 政策 解读 网页", "中国 科技 创新 网页",
    "中国 教育 发展 网页", "中国 医疗 健康 网页",
]


def load_registry():
    if os.path.exists(REGISTRY_PATH):
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_registry(registry):
    with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)

def is_blocked(url):
    domain = urlparse(url).netloc.lower()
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
        except:
            pass
    return result

def extract_content_title(filepath):
    if not os.path.exists(filepath) or os.path.getsize(filepath) < 500:
        return "", ""
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".pdf":
        if PdfReader is None:
            return "", ""
        try:
            reader = PdfReader(filepath)
            if reader.metadata and reader.metadata.get("/Title"):
                t = reader.metadata["/Title"].strip()
                if t and len(t) > 3:
                    return t, "metadata"
            for page in reader.pages[:3]:
                text = page.extract_text()
                if not text: continue
                lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 5]
                for l in lines[:5]:
                    if 4 < len(l) < 80 and "http" not in l:
                        if not re.match(r'^[\d\W]+$', l):
                            return l.strip(), "content"
            if lines:
                return lines[0][:80].strip(), "fallback"
        except:
            pass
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
        except:
            pass
    return "", ""

def safe_filename(title, ext=".pdf"):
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

def generate_content_summary(filepath):
    result = {"summary": "", "method": "", "char_count": 0}
    if not os.path.exists(filepath) or os.path.getsize(filepath) < 500:
        return result
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == ".pdf" and PdfReader:
            reader = PdfReader(filepath)
            texts = []
            for page in reader.pages[:5]:
                t = page.extract_text()
                if t: texts.append(t)
            full_text = " ".join(texts)
            lines = [l.strip() for l in full_text.split("\n") if l.strip() and len(l.strip()) > 10]
            meaningful = [l for l in lines if not re.match(r'^[\d\s\-—·.：:，,、/\\]+$', l)]
            summary = " ".join(meaningful[:15])[:500]
            result["summary"] = summary
            result["method"] = f"pypdf({len(reader.pages)}页)"
            result["char_count"] = len(full_text)
        elif ext in (".html", ".htm"):
            try:
                from bs4 import BeautifulSoup
                with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                    soup = BeautifulSoup(f.read(), "html.parser")
                for tag in soup(["script", "style", "nav", "footer"]):
                    tag.decompose()
                text = soup.get_text()
                lines = [l.strip() for l in text.splitlines() if l.strip() and len(l.strip()) > 10]
                result["summary"] = " ".join(lines[:20])[:500]
                result["method"] = "BeautifulSoup"
                result["char_count"] = len(" ".join(lines))
            except:
                pass
    except:
        pass
    return result

def assess_attachment_quality(filepath, source_url, fmt):
    score = 0
    reasons = []
    if not source_url or not source_url.strip():
        return {"score": 0, "passed": False, "reasons": ["无来源URL"]}
    if not os.path.exists(filepath):
        return {"score": 0, "passed": False, "reasons": ["文件不存在"]}
    size = os.path.getsize(filepath)
    if size < 1024:
        return {"score": 0, "passed": False, "reasons": [f"文件过小({size}byte)"]}
    with open(filepath, "rb") as f:
        header = f.read(20)
    fmt_lower = (fmt or "").lower()
    if fmt_lower == "pdf" and not header.startswith(b"%PDF"):
        return {"score": 0, "passed": False, "reasons": ["PDF文件头不正确"]}
    if fmt_lower not in ("html", "htm") and (b"<html" in header[:20].lower() or b"<!doctype" in header[:20].lower()):
        return {"score": 0, "passed": False, "reasons": ["HTML伪装"]}
    content_info = generate_content_summary(filepath)
    char_count = content_info.get("char_count", 0)
    summary_len = len(content_info.get("summary", ""))
    if char_count > 10000:
        score += 20
    elif char_count > 2000:
        score += 15
    elif char_count > 500:
        score += 10
    elif summary_len > 100:
        score += 5
    # 来源权威性
    domain = urlparse(source_url).netloc
    if any(d in domain for d in [".gov.cn", ".edu.cn", ".org.cn"]):
        score += 20
    elif any(d in domain for d in [".com.cn", ".ac.cn"]):
        score += 15
    elif domain:
        score += 10
    # 格式合规
    file_ext = os.path.splitext(filepath)[1].lower()
    expected_ext = f".{fmt_lower}"
    if expected_ext and file_ext == expected_ext:
        score += 20
    # 文件大小
    if size > 1000000:
        score += 20
    elif size > 100000:
        score += 15
    elif size > 5000:
        score += 10
    # 内容可提取
    if char_count > 1000:
        score += 20
    elif char_count > 200:
        score += 15
    elif summary_len > 100:
        score += 5
    passed = score >= 70
    return {"score": score, "passed": passed, "reasons": reasons, "content_summary": content_info.get("summary", "")[:500]}

def search_bing_batch(queries, max_results=3):
    """批量搜索一组查询，返回所有结果"""
    all_results = []
    for query in queries:
        try:
            bing_url = f"https://www.bing.com/search?q={requests.utils.quote(query)}&count=10&setlang=zh-Hans"
            resp = requests.get(bing_url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            for li in soup.select("#b_results > li.b_algo, .b_algo"):
                link = li.select_one("a[href]")
                if not link: continue
                url = link.get("href", "")
                if not url or is_blocked(url): continue
                title_el = li.select_one("h2")
                title = title_el.get_text(strip=True) if title_el else ""
                # PDF优先
                if "pdf" in query.lower() and not url.lower().endswith(".pdf") and not "pdf" in url.lower():
                    continue
                all_results.append({"title": title[:200], "url": url, "query": query})
                if len(all_results) >= max_results * len(queries):
                    break
            time.sleep(0.5)
        except:
            try:
                if DDGS:
                    with DDGS() as ddgs:
                        for r in ddgs.text(query, max_results=2):
                            url = r.get("href", "")
                            if url and not is_blocked(url):
                                all_results.append({"title": r.get("title","")[:200], "url": url, "query": query})
            except:
                pass
        time.sleep(0.3)
    return all_results

def download_file(url, save_path, timeout=30):
    if os.path.exists(save_path) and os.path.getsize(save_path) > 1024:
        return True, os.path.getsize(save_path)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True, stream=True)
        if resp.status_code == 200:
            content = resp.content
            if len(content) > 1024:
                os.makedirs(os.path.dirname(save_path), exist_ok=True)
                with open(save_path, "wb") as f:
                    f.write(content)
                return True, len(content)
            return False, f"TOO_SMALL:{len(content)}"
        return False, f"HTTP_{resp.status_code}"
    except Exception as e:
        return False, str(e)[:80]

def process_result(url, title, query, cat_dir, fmt, registry, existing_sha256, existing_urls, used_sha256_set, used_url_set):
    """处理单个搜索结果：下载→验证→质量考核→注册"""
    if is_blocked(url):
        return None
    if url in existing_urls or url in used_url_set:
        return None

    cat_path = os.path.join(POOL_DIR, cat_dir)
    os.makedirs(cat_path, exist_ok=True)

    safe_title = re.sub(r'[\\/:*?"<>|]', "_", title[:60]) if title else f"{cat_dir[:4]}_{fmt}_{random.randint(100,999)}"
    if not safe_title.endswith(f".{fmt}"):
        safe_title += f".{fmt}"
    save_path = os.path.join(cat_path, safe_title)

    success, size = download_file(url, save_path, timeout=30)
    if not success:
        return None

    # 验证
    if fmt == "pdf":
        vr = validate_pdf(save_path)
        if not vr.get("valid"):
            try: os.remove(save_path)
            except: pass
            return None
    else:
        vr = {"valid": True, "size_kb": round(size/1024, 1), "sha256": compute_sha256(save_path)}

    sha = vr.get("sha256", "")
    if sha and (sha in existing_sha256 or sha in used_sha256_set):
        try: os.remove(save_path)
        except: pass
        return None

    # 质量考核
    quality = assess_attachment_quality(save_path, url, fmt)
    if not quality.get("passed"):
        try: os.remove(save_path)
        except: pass
        return None

    # 重命名
    real_title, _ = extract_content_title(save_path)
    if real_title:
        new_name = safe_filename(real_title, f".{fmt}")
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
            except:
                pass

    # 内容总结
    cs_info = generate_content_summary(save_path)

    return {
        "sha256": sha,
        "filename": safe_title,
        "category": cat_dir,
        "format": fmt,
        "size_kb": vr.get("size_kb", round(size/1024, 1)),
        "source_url": url,
        "content_title": real_title or "",
        "content_summary": cs_info.get("summary", "")[:500],
        "content_summary_method": cs_info.get("method", ""),
        "content_char_count": cs_info.get("char_count", 0),
        "quality_score": quality.get("score", 0),
        "quality_reasons": quality.get("reasons", []),
        "first_seen": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "used": False,
        "used_date": None,
        "used_batch": None,
    }

def expand_category_fast(cat_dir, target_per_cat=200, workers=5):
    """快速扩充分类 - 并发搜索下载"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    os.makedirs(cat_path, exist_ok=True)

    # 当前状态
    existing_files = set()
    if os.path.isdir(cat_path):
        for f in os.listdir(cat_path):
            if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_") and not f.startswith("."):
                existing_files.add(f)

    current_total = len(existing_files)
    needed = target_per_cat - current_total
    if needed <= 0:
        print(f"[{cat_dir}] 已达标! {current_total} >= {target_per_cat}")
        return 0

    print(f"\n{'='*60}")
    print(f"[{cat_dir}] 当前{current_total}个, 目标{target_per_cat}, 需+{needed}")
    print(f"{'='*60}")

    # 加载注册表
    registry = load_registry()
    existing_sha256 = set()
    existing_urls = set()
    for sha, entry in registry.items():
        if entry.get("category") == cat_dir:
            existing_sha256.add(sha)
        url = entry.get("source_url")
        if url:
            existing_urls.add(url)

    # 构建查询池
    queries_pdf = list(PDF_QUERY_POOL)
    queries_html = list(HTML_QUERY_POOL)
    random.shuffle(queries_pdf)
    random.shuffle(queries_html)

    # 取前N条PDF查询（最多80）和前N条HTML查询（最多30）
    n_pdf_queries = min(80, len(queries_pdf))
    n_html_queries = min(30, len(queries_html))

    pdf_queries = queries_pdf[:n_pdf_queries]
    html_queries = queries_html[:n_html_queries]

    # 按70% PDF + 30% HTML分配
    n_pdf_target = max(1, int(needed * 0.7))
    n_html_target = needed - n_pdf_target

    print(f"  计划: PDF+{n_pdf_target} (从{n_pdf_queries}条查询), HTML+{n_html_target} (从{n_html_queries}条查询)")
    print(f"  并发搜索中 ({workers} workers)...\n")

    added_pdf = 0
    added_html = 0

    # 并发搜索PDF
    if added_pdf < n_pdf_target:
        pdf_batches = [pdf_queries[i:i+workers] for i in range(0, len(pdf_queries), workers)]
        for batch in pdf_batches:
            if added_pdf >= n_pdf_target:
                break
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {executor.submit(search_bing_batch, [q], 3): q for q in batch}
                for future in as_completed(futures):
                    if added_pdf >= n_pdf_target:
                        break
                    results = future.result()
                    for r in results:
                        if added_pdf >= n_pdf_target:
                            break
                        result_entry = process_result(
                            r["url"], r["title"], r["query"], cat_dir, "pdf",
                            registry, existing_sha256, existing_urls, set(), set()
                        )
                        if result_entry:
                            sha = result_entry["sha256"]
                            if sha:
                                registry[sha] = result_entry
                                existing_sha256.add(sha)
                            existing_urls.add(r["url"])
                            added_pdf += 1
                            print(f"  [+] PDF #{added_pdf}: {result_entry['filename'][:60]} ({result_entry['quality_score']}/100)")
                            if added_pdf >= n_pdf_target:
                                break

    # 并发搜索HTML
    if added_html < n_html_target:
        html_batches = [html_queries[i:i+workers] for i in range(0, len(html_queries), workers)]
        for batch in html_batches:
            if added_html >= n_html_target:
                break
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {executor.submit(search_bing_batch, [q], 3): q for q in batch}
                for future in as_completed(futures):
                    if added_html >= n_html_target:
                        break
                    results = future.result()
                    for r in results:
                        if added_html >= n_html_target:
                            break
                        result_entry = process_result(
                            r["url"], r["title"], r["query"], cat_dir, "html",
                            registry, existing_sha256, existing_urls, set(), set()
                        )
                        if result_entry:
                            sha = result_entry["sha256"]
                            if sha:
                                registry[sha] = result_entry
                                existing_sha256.add(sha)
                            existing_urls.add(r["url"])
                            added_html += 1
                            print(f"  [+] HTML #{added_html}: {result_entry['filename'][:60]} ({result_entry['quality_score']}/100)")
                            if added_html >= n_html_target:
                                break

    # 保存注册表
    save_registry(registry)

    total_added = added_pdf + added_html
    print(f"\n[{cat_dir}] 完成! +{total_added} (PDF:{added_pdf}, HTML:{added_html})")
    print(f"  总计现: {current_total + total_added} 文件")

    return total_added


def main():
    import argparse
    parser = argparse.ArgumentParser(description="快速批量扩充附件池")
    parser.add_argument("--workers", type=int, default=5, help="并发数（默认5）")
    parser.add_argument("--cat", type=str, help="指定分类，如 01, 02...")
    parser.add_argument("--all", action="store_true", help="处理所有分类")
    parser.add_argument("--target", type=int, default=200, help="每分类目标文件数")
    args = parser.parse_args()

    cats = [args.cat] if args.cat else (CATEGORY_DIRS if args.all else [])
    if not cats:
        print("指定 --all 处理所有分类 或 --cat 分类编号")
        return

    total_added = 0
    for cat_dir in cats:
        if cat_dir.startswith("0"):
            # 转换简写为完整名
            for full in CATEGORY_DIRS:
                if full.startswith(cat_dir) or cat_dir in full:
                    cat_dir = full
                    break
        added = expand_category_fast(cat_dir, args.target, args.workers)
        total_added += added

    # 最后重建所有索引
    print(f"\n{'='*60}")
    print(f"全部完成! 总新增: {total_added}")
    print(f"正在重建索引...")
    import subprocess
    subprocess.run([sys.executable, "pool_manager_v6.py", "--rebuild-index"], capture_output=True)
    print("索引重建完成")

if __name__ == "__main__":
    main()
