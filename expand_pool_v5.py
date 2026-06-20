#!/usr/bin/env python3
"""
附件池 v5 — 全量重命名+扩充
Phase 1: 扫描现有文件，读取内容提取真实标题，重命名，构建索引
Phase 2: 扩充至每分类50条，新文件同样基于内容命名
"""
import os, sys, json, re, time, hashlib
from pathlib import Path
from urllib.parse import urlparse, unquote

import requests
from ddgs import DDGS
from pypdf import PdfReader

BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
POOL_DIR = os.path.join(BASE_DIR, "attachments_pool")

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
# 内容提取 + 智能命名
# ============================================================

def extract_pdf_title(filepath):
    """从PDF提取真实标题"""
    try:
        reader = PdfReader(filepath)
        # 方法1: metadata中的Title
        if reader.metadata and reader.metadata.get("/Title"):
            t = reader.metadata["/Title"].strip()
            if t and len(t) > 3 and not t.endswith(".pdf"):
                return t

        # 方法2: 第一页文本找标题
        for page in reader.pages[:3]:
            text = page.extract_text()
            if not text:
                continue
            lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 5]

            # 找最大号字体文本（如果有格式信息）
            # 否则取前几行中有意义的
            meaningful = []
            for l in lines:
                # 过滤乱码/无关行
                if re.search(r'[/G\d]', l) and len(re.findall(r'[G\d]', l)) > len(l)*0.3:
                    continue
                if re.match(r'^[\d\s\-—·.：:，,、]+$', l):
                    continue
                if len(l) > 200:
                    l = l[:200]
                meaningful.append(l)

            if meaningful:
                # 取前1-3行，找最像标题的
                for l in meaningful[:5]:
                    # 标题特征：不太长(5-60字)，不含URL，不含明显的正文特征
                    if 4 < len(l) < 80 and "http" not in l and "www" not in l:
                        if not re.match(r'^[\d\W]+$', l):
                            return l.strip()
                # fallback: 取第一行
                if meaningful:
                    return meaningful[0][:80].strip()

        return ""
    except Exception:
        return ""


def extract_html_title(filepath):
    """从HTML提取标题"""
    try:
        from bs4 import BeautifulSoup
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            soup = BeautifulSoup(f.read(), "html.parser")
        title_tag = soup.find("title")
        if title_tag and title_tag.get_text(strip=True):
            return title_tag.get_text(strip=True)[:100]
        # fallback: h1
        h1 = soup.find("h1")
        if h1 and h1.get_text(strip=True):
            return h1.get_text(strip=True)[:100]
        return ""
    except Exception:
        return ""


def extract_xlsx_title(filepath):
    """从Excel提取标题（取sheet名+首行列头）"""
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
        wb.close()
        if headers:
            title = " | ".join(headers)
            if sheet_name and sheet_name not in title:
                title = f"{sheet_name} — {title}"
            return title[:120]
        return sheet_name or ""
    except Exception:
        return ""


def extract_csv_title(filepath):
    """从CSV提取标题（首行列名）"""
    try:
        import pandas as pd
        df = pd.read_csv(filepath, nrows=0, encoding="utf-8-sig")
        cols = list(df.columns)[:5]
        if cols:
            return " | ".join(str(c).strip()[:30] for c in cols if str(c).strip())[:120]
        return ""
    except Exception:
        return ""


def extract_content_title(filepath):
    """通用：根据文件类型提取真实内容标题"""
    if not os.path.exists(filepath) or os.path.getsize(filepath) < 500:
        return "", "文件太小"

    ext = os.path.splitext(filepath)[1].lower()

    # PDF
    if ext == ".pdf":
        # 先校验是否为真实PDF
        with open(filepath, "rb") as f:
            header = f.read(20)
        if not header.startswith(b"%PDF"):
            if b"<html" in header.lower() or b"<!doctype" in header.lower():
                return "", "HTML_MASQUERADE"
            return "", f"BAD_HEADER:{header[:10]}"

        title = extract_pdf_title(filepath)
        if title:
            return title, "PDF内容提取"
        return "", "无内容提取"

    # HTML
    elif ext in (".html", ".htm"):
        title = extract_html_title(filepath)
        if title:
            return title, "HTML标题提取"
        return "", "无标题"

    # XLSX/XLS
    elif ext in (".xlsx", ".xls", ".xlsm"):
        title = extract_xlsx_title(filepath)
        if title:
            return title, "Excel表头提取"
        return "", "无表头"

    # CSV
    elif ext == ".csv":
        title = extract_csv_title(filepath)
        if title:
            return title, "CSV列名提取"
        return "", "无列名"

    # JSON
    elif ext == ".json":
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and len(data) > 0:
                return f"JSON数组[{len(data)}条]", "JSON结构"
            elif isinstance(data, dict):
                keys = list(data.keys())[:5]
                return f"JSON对象: {', '.join(keys)}", "JSON结构"
        except Exception:
            pass
        return "", "JSON解析失败"

    return "", "不支持格式"


def safe_filename(title, ext=".pdf"):
    """将标题转换为安全的文件名"""
    if not title or not title.strip():
        return None

    # 清理特殊字符
    name = title.strip().replace("/", "_").replace("\\", "_")
    name = re.sub(r'[\\/:*?"<>|\n\r\t]+', "_", name)
    # 合并多个空格/下划线
    name = re.sub(r'[_\s]{2,}', "_", name)
    # 去掉首尾空白和标点
    name = name.strip("._- ")
    # 限制长度
    name = name[:120]

    if not name or len(name) < 4:
        return None

    # 确保有扩展名
    if not name.lower().endswith(ext.lower()):
        name += ext

    # 避免过长的单一段落
    if len(name) > 130:
        # 截断到120再补扩展名
        base = name[:115].rsplit("_", 1)[0] if "_" in name[:115] else name[:115]
        name = base.strip("._- ") + ext

    return name


def compute_sha256(filepath):
    try:
        with open(filepath, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except Exception:
        return ""


def validate_pdf(filepath):
    """验证PDF并提取元数据"""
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
    try:
        reader = PdfReader(filepath)
        result["pages"] = len(reader.pages)
        texts = []
        for i, page in enumerate(reader.pages):
            if i >= 3: break
            t = page.extract_text()
            if t:
                texts.append(t)
        result["text_preview"] = " ".join(texts)[:1500].replace("\n", " ")
    except Exception as e:
        result["text_preview"] = f"PARSE_ERR:{str(e)[:100]}"
    return result


# ============================================================
# Phase 1: 扫描+重命名+建索引
# ============================================================

def phase1_rename_and_index(cat_dir):
    """扫描现有文件，提取内容标题，重命名，建索引"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    if not os.path.isdir(cat_path):
        os.makedirs(cat_path, exist_ok=True)
        return [], {}

    # 获取所有文件（排除隐藏文件和索引）
    files = sorted([
        f for f in os.listdir(cat_path)
        if os.path.isfile(os.path.join(cat_path, f))
        and not f.startswith("_")
        and not f.startswith(".")
    ])

    index = {}
    renamed_log = []
    sha256_set = set()

    print(f"\n{'='*60}")
    print(f"[{cat_dir}] Phase 1: 扫描{len(files)}个现有文件...")
    print(f"{'='*60}")

    for old_name in files:
        old_path = os.path.join(cat_path, old_name)
        ext = os.path.splitext(old_name)[1].lower()
        size_kb = round(os.path.getsize(old_path) / 1024, 1)

        # 确定文件类型
        if ext == ".pdf":
            vr = validate_pdf(old_path)
            if not vr.get("valid"):
                # 无效PDF - 记录但跳过
                print(f"  [SKIP-INVALID] {old_name[:60]} ({vr.get('text_preview','?')})")
                index[old_name] = {
                    "valid": False,
                    "size_kb": size_kb,
                    "error": vr.get("text_preview", ""),
                    "sha256": vr.get("sha256", ""),
                }
                continue

            ft = "pdf"
        elif ext in (".xlsx", ".xls", ".xlsm"):
            ft = "xlsx"
            vr = {"valid": True, "size_kb": size_kb, "sha256": compute_sha256(old_path), "pages": 0, "text_preview": ""}
        elif ext == ".csv":
            ft = "csv"
            vr = {"valid": True, "size_kb": size_kb, "sha256": compute_sha256(old_path), "pages": 0, "text_preview": ""}
        elif ext in (".html", ".htm"):
            ft = "html"
            vr = {"valid": True, "size_kb": size_kb, "sha256": compute_sha256(old_path), "pages": 0, "text_preview": ""}
        elif ext == ".json":
            ft = "json"
            vr = {"valid": True, "size_kb": size_kb, "sha256": compute_sha256(old_path), "pages": 0, "text_preview": ""}
        else:
            ft = ext.lstrip(".")
            vr = {"valid": True, "size_kb": size_kb, "sha256": compute_sha256(old_path), "pages": 0, "text_preview": ""}

        sha = vr.get("sha256", "")

        # 提取内容标题
        real_title, method = extract_content_title(old_path)

        # 生成新文件名
        new_name = safe_filename(real_title, ext) if real_title else None

        if new_name and new_name.lower() != old_name.lower() and new_name != old_name:
            new_path = os.path.join(cat_path, new_name)
            try:
                # 如果新文件名已存在，加后缀
                if os.path.exists(new_path):
                    base, ext2 = os.path.splitext(new_name)
                    new_name = f"{base}_v2{ext2}"
                    new_path = os.path.join(cat_path, new_name)

                os.rename(old_path, new_path)
                renamed_log.append((old_name, new_name))
                print(f"  [RENAME] {old_name[:50]} → {new_name[:50]}")
                old_name = new_name
                old_path = new_path
            except Exception as e:
                print(f"  [RENAME-FAIL] {old_name[:50]}: {e}")
        elif new_name:
            print(f"  [OK] {old_name[:50]} (已合理)")
        else:
            print(f"  [NO-TITLE] {old_name[:50]} ({size_kb}KB)")

        # 生成描述
        description = ""
        if real_title:
            description = real_title[:200]
        elif vr.get("text_preview") and vr["text_preview"] not in ("", "HTML_MASQUERADE") and not vr["text_preview"].startswith("PARSE_ERR"):
            description = vr["text_preview"][:200]
        else:
            description = f"{ft.upper()}文件, {size_kb}KB"

        index[old_name] = {
            "valid": vr.get("valid", True),
            "格式": ft,
            "大小KB": size_kb,
            "sha256": sha,
            "页数": vr.get("pages", 0),
            "描述": description[:300],
            "内容标题": real_title or "",
            "提取方式": method or "文件名",
        }

        if sha:
            sha256_set.add(sha)

    # 保存索引
    idx_path = os.path.join(cat_path, "_index.json")
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"[{cat_dir}] Phase 1完成: {len(index)}文件已索引, {len(renamed_log)}个重命名")

    return renamed_log, index


# ============================================================
# Phase 2: 扩充至50
# ============================================================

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


def search_ddgs(query, filetype, max_results=5):
    """DDGS搜索"""
    results = []
    full_query = f"{query} filetype:{filetype}" if filetype else query
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(full_query, max_results=max_results):
                url = r.get("href", "")
                if url and not is_blocked(url):
                    results.append({
                        "title": r.get("title", "")[:200],
                        "url": url,
                        "snippet": r.get("body", "")[:300],
                    })
    except Exception as e:
        print(f"      [DDGS-ERR] {str(e)[:80]}")
    return results


def download_file(url, save_path, timeout=60):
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


# 搜索配置 - 每分类扩充用关键词
EXPANSION_QUERIES = {
    "01_互联网与平台业务": [
        ("中国互联网 发展报告 2025 site:gov.cn", "pdf"),
        ("中国平台经济 反垄断 政策 site:gov.cn", "pdf"),
        ("中国电子商务 发展报告 site:mofcom.gov.cn", "pdf"),
        ("数字经济 数据要素 市场 白皮书 site:gov.cn", "pdf"),
        ("中国云计算 市场 研究 报告", "pdf"),
        ("互联网 用户 行为 数据 分析 报告", "pdf"),
        ("中国移动互联网 年度 报告", "pdf"),
        ("互联网 平台 社会责任 报告", "pdf"),
        ("中国网络安全 态势 报告 site:cert.org.cn", "pdf"),
        ("网络 数据安全 管理 条例", "pdf"),
        ("中国 电商 GMV 数据", "csv"),
        ("互联网 行业 薪酬 数据 2025", "csv"),
        ("中国 互联网 百强 企业 榜单", "xlsx"),
        ("CNNIC 互联网 报告 site:cnnic.net.cn", "pdf"),
        ("中国信通院 数字经济 白皮书", "pdf"),
        ("互联网 信息 服务 管理规定", "pdf"),
        ("中国 短视频 市场 报告", "pdf"),
        ("中国 社交 平台 用户 数据 报告", "pdf"),
    ],
    "02_科技软件与AI工作流": [
        ("中国人工智能 发展报告 site:caict.ac.cn", "pdf"),
        ("大模型 技术 白皮书 2025", "pdf"),
        ("AI 大模型 备案 管理办法", "pdf"),
        ("生成式AI 服务 管理 规定", "pdf"),
        ("中国 软件业 统计 公报 site:miit.gov.cn", "pdf"),
        ("企业 数字化转型 指数 报告", "pdf"),
        ("中国 开源 生态 发展 报告", "pdf"),
        ("AI 伦理 治理 政策 研究", "pdf"),
        ("中国 SaaS 云计算 市场 报告", "pdf"),
        ("数据安全 技术 能力 白皮书", "pdf"),
        ("中国 智能制造 发展 报告", "pdf"),
        ("AI Agent 产业 落地 报告", "pdf"),
        ("中国 芯片 半导体 产业 报告", "pdf"),
        ("软件 著作权 登记 数据", "csv"),
        ("中国 AI 企业 融资 数据", "xlsx"),
        ("信息通信 业 统计 公报", "pdf"),
    ],
    "03_游戏与互动内容": [
        ("中国游戏 产业 报告 site:cgigc.com.cn", "pdf"),
        ("游戏 版号 审批 信息 统计", "pdf"),
        ("中国游戏 出海 年度 报告", "pdf"),
        ("电竞 产业 发展 报告 2025", "pdf"),
        ("移动游戏 用户 行为 报告", "pdf"),
        ("二次元 游戏 市场 规模 报告", "pdf"),
        ("小游戏 H5 游戏 市场 报告", "pdf"),
        ("游戏 直播 短视频 报告", "pdf"),
        ("全球 游戏 市场 数据 报告", "pdf"),
        ("游戏 企业 社会 责任 报告", "pdf"),
        ("中国 游戏 人才 培养 报告", "pdf"),
        ("网络游戏 管理 办法 通知", "pdf"),
        ("游戏 行业 投融资 数据", "csv"),
        ("中国 游戏 IP 价值 报告", "pdf"),
        ("China gaming market report 2025", "pdf"),
    ],
    "04_品牌市场与电商零售": [
        ("中国 零售 业 发展 报告 site:mofcom.gov.cn", "pdf"),
        ("中国 消费者 洞察 趋势 报告", "pdf"),
        ("直播 电商 发展 报告 2025", "pdf"),
        ("中国 快消品 市场 年度 报告", "pdf"),
        ("品牌 营销 数字 化 转型 报告", "pdf"),
        ("新消费 品牌 成长 报告", "pdf"),
        ("即时 零售 市场 研究 报告", "pdf"),
        ("跨境 电商 政策 发展 报告", "pdf"),
        ("中国 物流 供应链 报告 2025", "pdf"),
        ("社交 电商 私域 运营 报告", "pdf"),
        ("中国 电商 平台 竞争 分析", "pdf"),
        ("农产品 电商 上行 报告", "pdf"),
        ("中国 零售 百强 数据", "xlsx"),
        ("电商 平台 GMV 排名 数据", "csv"),
        ("中国 消费 市场 趋势 白皮书", "pdf"),
    ],
    "05_投资战略_专业服务与企业经营": [
        ("中国 上市 公司 发展 报告", "pdf"),
        ("中国 并购 市场 年度 报告", "pdf"),
        ("私募 股权 投资 市场 报告", "pdf"),
        ("中国 咨询 行业 发展 报告", "pdf"),
        ("供应链 管理 最佳 实践 报告", "pdf"),
        ("企业 ESG 报告 披露 指南", "pdf"),
        ("中国 独角兽 企业 榜单", "pdf"),
        ("中国 企业 数字化 转型 报告", "pdf"),
        ("IPO 审核 数据 统计 2025", "xlsx"),
        ("中国 制造 业 转型 升级 报告", "pdf"),
        ("战略 管理 咨询 行业 报告", "pdf"),
        ("中国 企业 500强 名单 数据", "xlsx"),
        ("中国 家族 企业 传承 报告", "pdf"),
        ("企业 合规 管理 指引", "pdf"),
        ("中国 专精特新 企业 报告", "pdf"),
    ],
    "06_金融服务与财富投研": [
        ("中国 金融稳定 报告 site:pbc.gov.cn", "pdf"),
        ("中国 货币 政策 执行 报告 site:pbc.gov.cn", "pdf"),
        ("中国 财富 管理 市场 年度 报告", "pdf"),
        ("中国 银行 业 年度 发展 报告", "pdf"),
        ("中国 证券 业 发展 报告", "pdf"),
        ("中国 基金 行业 年度 报告", "pdf"),
        ("中国 保险 行业 发展 报告", "pdf"),
        ("金融 科技 发展 报告 2025", "pdf"),
        ("中国 债券 市场 年度 报告", "pdf"),
        ("数字 货币 区块链 金融 报告", "pdf"),
        ("个人 养老金 发展 报告", "pdf"),
        ("中国 上市 银行 分析 报告", "pdf"),
        ("中国 股市 投资 者 数据", "xlsx"),
        ("沪深300 指数 成分 数据", "csv"),
        ("中国 金融 监管 政策 汇编", "pdf"),
    ],
    "07_教育科研与生命科学": [
        ("中国 教育 事业 统计 公报 site:moe.gov.cn", "pdf"),
        ("中国 高等 教育 质量 报告", "pdf"),
        ("职业 教育 改革 发展 报告", "pdf"),
        ("国家 自然 科学 基金 年度 报告", "pdf"),
        ("中国 留学 回国 发展 报告", "pdf"),
        ("全球 药物 研发 趋势 报告", "pdf"),
        ("中国 药品 监管 年度 报告", "pdf"),
        ("中医 药 发展 白皮书", "pdf"),
        ("中国 医疗 质量 安全 报告", "pdf"),
        ("生物 医药 产业 发展 报告", "pdf"),
        ("医疗 器械 注册 审批 数据", "xlsx"),
        ("中国 公共 卫生 统计 年鉴", "pdf"),
        ("中国 科研 论文 发表 数据", "csv"),
        ("中国 科技 人才 发展 报告", "pdf"),
    ],
    "08_法律_政务与公共服务": [
        ("中国 政府 工作 报告 site:gov.cn", "pdf"),
        ("中国 法治 建设 年度 报告", "pdf"),
        ("中国 营商 环境 评估 报告", "pdf"),
        ("最高 人民 法院 工作 报告", "pdf"),
        ("中国 知识 产权 保护 白皮书", "pdf"),
        ("数据 出境 安全 评估 办法", "pdf"),
        ("中国 社会 组织 发展 报告", "pdf"),
        ("劳动 合同 社会 保障 法规", "pdf"),
        ("中国 碳 排放 交易 报告", "pdf"),
        ("数字 政府 建设 发展 报告", "pdf"),
        ("中国 行政 许可 改革 报告", "pdf"),
        ("各省 GDP 财政 数据", "xlsx"),
        ("中国 法律 服务 行业 报告", "pdf"),
        ("个人 信息 保护 法 实施 报告", "pdf"),
    ],
}


def phase2_expand(cat_dir, target=50):
    """扩充分类至target个"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    idx_path = os.path.join(cat_path, "_index.json")

    # 加载现有索引
    if os.path.exists(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            index = json.load(f)
    else:
        index = {}

    # 实际文件计数（包括索引外的）
    disk_files = set()
    if os.path.isdir(cat_path):
        for f in os.listdir(cat_path):
            if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_") and not f.startswith("."):
                disk_files.add(f)

    # 只计有效文件
    valid_in_index = sum(1 for v in index.values() if v.get("valid", True))
    current = max(valid_in_index, len(disk_files))
    needed = target - current

    print(f"\n{'='*60}")
    print(f"[{cat_dir}] Phase 2: 当前{current}个有效 → 目标{target}个, 需新增{needed}个")
    print(f"{'='*60}")

    if needed <= 0:
        print(f"✅ 已达标!")
        return 0

    # 收集已有的SHA256防重复
    sha256_set = set()
    for info in index.values():
        sha = info.get("sha256", "")
        if sha:
            sha256_set.add(sha)

    # 已有的URL防重复
    existing_urls = set()

    added = 0
    new_entries = {}

    # 搜索并下载
    queries = EXPANSION_QUERIES.get(cat_dir, [])
    random_qi = 0
    import random

    for qi, (query, file_type) in enumerate(queries):
        if added >= needed:
            break

        print(f"  [{qi+1}/{len(queries)}] 搜索: {query[:60]}...")

        # 尝试搜索
        results = search_ddgs(query, file_type, max_results=6)
        if not results:
            print(f"    → 无结果")
            time.sleep(0.5)
            continue

        for ri, r in enumerate(results[:4]):
            if added >= needed:
                break

            url = r["url"]
            if is_blocked(url):
                continue
            if url in existing_urls:
                continue

            # 生成临时文件名
            safe_name = r["title"][:80] if r["title"] else f"download_{qi}_{ri}"
            safe_name = re.sub(r'[\\/:*?"<>|]', "_", safe_name)
            if not safe_name.endswith(f".{file_type}"):
                safe_name += f".{file_type}"

            save_path = os.path.join(cat_path, safe_name)
            print(f"    [{ri+1}] {url[:80]}...", end=" ")

            success, size = download_file(url, save_path, timeout=25)
            if not success:
                print(f"[FAIL] {size}")
                continue

            # 校验
            if file_type == "pdf":
                vr = validate_pdf(save_path)
                if not vr.get("valid"):
                    print(f"[INVALID] {vr.get('text_preview','?')[:50]}")
                    os.remove(save_path)
                    continue
            else:
                vr = {"valid": True, "size_kb": round(size/1024, 1), "sha256": compute_sha256(save_path), "pages": 0, "text_preview": ""}

            sha = vr.get("sha256", "")
            if sha and sha in sha256_set:
                print("[DUP-SHA]")
                os.remove(save_path)
                continue

            # 提取内容标题 → 重命名
            real_title, _ = extract_content_title(save_path)
            if real_title:
                new_name = safe_filename(real_title, f".{file_type}")
                if new_name:
                    new_path = os.path.join(cat_path, new_name)
                    if os.path.exists(new_path) and new_path != save_path:
                        base, ext = os.path.splitext(new_name)
                        new_name = f"{base}_v{random.randint(10,99)}{ext}"
                        new_path = os.path.join(cat_path, new_name)
                    try:
                        os.rename(save_path, new_path)
                        save_path = new_path
                        safe_name = new_name
                        print(f"[OK→{new_name[:60]}]", end=" ")
                    except Exception:
                        pass

            existing_urls.add(url)
            if sha:
                sha256_set.add(sha)

            new_entries[safe_name] = {
                "valid": True,
                "格式": file_type,
                "大小KB": vr.get("size_kb", 0),
                "sha256": sha,
                "页数": vr.get("pages", 0),
                "描述": (real_title or vr.get("text_preview", ""))[:300],
                "内容标题": real_title or "",
                "来源URL": url,
            }
            added += 1
            print(f"✓ #{added}")
            time.sleep(0.3)

        time.sleep(1.0)

    # 合并并保存
    index.update(new_entries)
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"\n[{cat_dir}] Phase 2完成: +{added}新增 | 总计{len(index)}文件")
    return added


# ============================================================
# Main
# ============================================================

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--cat", type=str, help="Specific category to process")
    parser.add_argument("--all", action="store_true", help="Process all categories")
    parser.add_argument("--rename-only", action="store_true", help="Only Phase 1 (rename+index)")
    parser.add_argument("--expand-only", action="store_true", help="Only Phase 2 (expand)")
    parser.add_argument("--target", type=int, default=50, help="Target per category")
    args = parser.parse_args()

    cats = [args.cat] if args.cat else (CATEGORY_DIRS if args.all else [])
    if not cats:
        print("Usage: python expand_pool_v5.py --all OR --cat <name> [--rename-only] [--expand-only]")
        print("Categories:")
        for c in CATEGORY_DIRS:
            cat_path = os.path.join(POOL_DIR, c)
            idx_path = os.path.join(cat_path, "_index.json")
            count = len([f for f in os.listdir(cat_path) if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_")]) if os.path.isdir(cat_path) else 0
            print(f"  {c}: {count} files")
        return

    total_renamed = 0
    total_added = 0

    for cat_dir in cats:
        if not args.expand_only:
            renamed, index = phase1_rename_and_index(cat_dir)
            total_renamed += len(renamed)

        if not args.rename_only:
            added = phase2_expand(cat_dir, args.target)
            total_added += added

    print(f"\n{'='*60}")
    print(f"全部完成!")
    print(f"重命名: {total_renamed}个")
    print(f"新增: {total_added}个")
    print(f"{'='*60}")
    for c in CATEGORY_DIRS:
        cat_path = os.path.join(POOL_DIR, c)
        idx_path = os.path.join(cat_path, "_index.json")
        if os.path.exists(idx_path):
            with open(idx_path, "r", encoding="utf-8") as f:
                idx = json.load(f)
            valid = sum(1 for v in idx.values() if v.get("valid", True))
            print(f"  {c}: {len(idx)}总 / {valid}有效")
        elif os.path.isdir(cat_path):
            count = len([f for f in os.listdir(cat_path) if not f.startswith("_")])
            print(f"  {c}: {count}文件(无索引)")

if __name__ == "__main__":
    main()
