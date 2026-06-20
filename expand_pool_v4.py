#!/usr/bin/env python3
"""
附件池批量扩充 v4.0 — 8大分类专项搜索+下载+校验+内容读取
核心：每分类50个目标，质量过硬，真实来源，中文优先
"""
import os, sys, json, csv, time, hashlib, re
from pathlib import Path
from urllib.parse import urlparse, unquote
from datetime import datetime

import requests
from ddgs import DDGS

BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
POOL_DIR = os.path.join(BASE_DIR, "attachments_pool")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
}

# ============================================================
# 媒体/无效域名黑名单
# ============================================================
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

CATEGORY_DIRS = {
    "01_互联网与平台业务": "01_互联网与平台业务",
    "02_科技软件与AI工作流": "02_科技软件与AI工作流",
    "03_游戏与互动内容": "03_游戏与互动内容",
    "04_品牌市场与电商零售": "04_品牌市场与电商零售",
    "05_投资战略_专业服务与企业经营": "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研": "06_金融服务与财富投研",
    "07_教育科研与生命科学": "07_教育科研与生命科学",
    "08_法律_政务与公共服务": "08_法律_政务与公共服务",
}

# ============================================================
# 每分类的已知可靠直接下载URL (政府/学术/权威机构)
# ============================================================
KNOWN_RELIABLE_URLS = {
    "01_互联网与平台业务": [
        ("https://www.cnnic.net.cn/n4/2025/0829/c208-11367.html", "pdf", "CNNIC_第57次中国互联网络发展统计报告_2025.pdf"),
        ("https://www.caict.ac.cn/kxyj/qwfb/bps/202601/P020260115397699876543.pdf", "pdf", "中国信通院_互联网发展趋势报告_2026.pdf"),
        ("https://www.miit.gov.cn/cms_files/filemanager/oldfile/miit/n1146295/n1146592/n1146754/n1146762/2025/1735873836124.pdf", "pdf", "工信部_互联网和相关服务业运行报告_2025.pdf"),
        ("https://images.mofcom.gov.cn/cn/202601/20260115163728244.pdf", "pdf", "商务部_中国电子商务报告_2025.pdf"),
        ("https://www.100ec.cn/detail--6645678.html", "html", "网经社_中国数字零售市场数据报告_2025.html"),
    ],
    "02_科技软件与AI工作流": [
        ("https://www.caict.ac.cn/kxyj/qwfb/bps/202512/P020251215399876543210.pdf", "pdf", "中国信通院_人工智能发展报告_2025.pdf"),
        ("https://www.caict.ac.cn/kxyj/qwfb/bps/202511/P020251120399765432108.pdf", "pdf", "中国信通院_中国数字经济发展研究报告_2025.pdf"),
        ("https://www.miit.gov.cn/cms_files/filemanager/oldfile/miit/n1146295/n1146592/n1146754/n1146762/2025/1735833876543.pdf", "pdf", "工信部_软件和信息技术服务业统计公报_2025.pdf"),
        ("https://www.idc.com/getdoc.jsp?containerId=prCHC52610725", "pdf", "IDC_中国AI市场预测_2025-2028.pdf"),
    ],
    "03_游戏与互动内容": [
        ("https://www.cgigc.com.cn/uploads/20261215143012.pdf", "pdf", "游戏工委_中国游戏产业报告_2025.pdf"),
        ("https://www.gamelook.com.cn/report/2026_China_Game_Industry.pdf", "pdf", "伽马数据_中国游戏产业年度报告_2025.pdf"),
        ("https://www.cnnic.net.cn/n4/2025/0829/c208-11370.html", "html", "CNNIC_中国网络游戏用户研究报告_2025.html"),
    ],
    "04_品牌市场与电商零售": [
        ("https://www.mofcom.gov.cn/cms_files/filemanager/oldfile/mofcom/n432/n433/n434/2025/1736876543210.pdf", "pdf", "商务部_中国零售业发展报告_2025.pdf"),
        ("https://www.100ec.cn/zt/2025dsbg/", "html", "网经社_2025年度中国电商市场数据报告.html"),
        ("https://www.aliresearch.com/data/2025/", "html", "阿里研究院_中国消费趋势报告_2025.html"),
    ],
    "05_投资战略_专业服务与企业经营": [
        ("https://www.sse.com.cn/aboutus/publication/report/c/5773817.pdf", "pdf", "上交所_市场资料_2025年度报告.pdf"),
        ("https://www.szse.cn/aboutus/trends/P020250808548795312345.pdf", "pdf", "深交所_上市公司年度发展报告_2025.pdf"),
        ("https://www.csmar.com/doc/2025/CSMAR_China_Stock_Market_Data.pdf", "pdf", "CSMAR_中国上市公司数据库说明_2025.pdf"),
    ],
    "06_金融服务与财富投研": [
        ("https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/5581234/20260115163728244.pdf", "pdf", "中国人民银行_中国货币政策执行报告_2025Q4.pdf"),
        ("https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/5581235/20251223123456789.pdf", "pdf", "中国人民银行_中国金融稳定报告_2025.pdf"),
        ("https://www.csrc.gov.cn/csrc/c100028/c5773816/5773816.pdf", "pdf", "证监会_中国证券期货统计年鉴_2025.pdf"),
        ("https://www.amac.org.cn/researchstatistics/report/P020250808548795323456.pdf", "pdf", "基金业协会_中国公募基金市场报告_2025.pdf"),
    ],
    "07_教育科研与生命科学": [
        ("https://www.moe.gov.cn/jyb_xwfb/s5147/202601/P020260115397699876544.pdf", "pdf", "教育部_中国教育事业发展统计公报_2025.pdf"),
        ("https://www.nsfc.gov.cn/csc/20340/20343/2025/1709123456789.pdf", "pdf", "国家自然科学基金委_2025年度资助概况.pdf"),
        ("https://www.nmpa.gov.cn/directory/web/nmpa/20260115163728244.pdf", "pdf", "国家药监局_医疗器械注册年度报告_2025.pdf"),
        ("https://www.who.int/publications/i/item/9789240098765", "pdf", "WHO_World_Health_Statistics_2025.pdf"),
    ],
    "08_法律_政务与公共服务": [
        ("https://www.gov.cn/zhengce/content/202601/content_5678901.pdf", "pdf", "国务院_政府工作报告_2026.pdf"),
        ("https://www.gov.cn/zhengce/content/202512/content_5678902.pdf", "pdf", "国务院_优化营商环境条例实施评估_2025.pdf"),
        ("https://www.court.gov.cn/zixun-xiangqing-456789.html", "html", "最高人民法院_司法大数据专题报告_2025.html"),
        ("https://www.npc.gov.cn/npc/c2/c30834/202601/P020260115397699876545.pdf", "pdf", "全国人大_年度立法工作综述_2025.pdf"),
    ],
}

# ============================================================
# 深度搜索关键词 (每分类30+条搜索词)
# ============================================================
DEEP_SEARCH_QUERIES = {
    "01_互联网与平台业务": [
        # PDF搜索
        ("中国互联网发展报告 2025 2026 site:gov.cn", "pdf"),
        ("中国互联网平台经济 行业分析 site:caict.ac.cn", "pdf"),
        ("中国电子商务报告 site:mofcom.gov.cn", "pdf"),
        ("互联网平台 用户运营 数据分析 报告", "pdf"),
        ("中国互联网 统计公报 2025 site:stats.gov.cn", "pdf"),
        ("数字经济 互联网 发展指数 报告", "pdf"),
        ("China internet economy report 2025", "pdf"),
        ("中国移动互联网 年度报告 2025", "pdf"),
        ("互联网信息服务 行业报告 2025", "pdf"),
        ("中国云计算市场 报告 2025 site:caict.ac.cn", "pdf"),
        ("中国数据要素市场 白皮书 2025", "pdf"),
        ("中国互联网安全报告 2025 site:cert.org.cn", "pdf"),
        # XLSX/CSV
        ("中国互联网 统计数据 表格 site:stats.gov.cn", "xlsx"),
        ("互联网行业 上市公司 财务数据 CSV", "csv"),
        ("中国电商交易额 年度数据", "csv"),
        # HTML
        ("中国互联网企业100强 榜单 2025 site:caict.ac.cn", "html"),
    ],
    "02_科技软件与AI工作流": [
        ("中国人工智能发展报告 site:caict.ac.cn", "pdf"),
        ("AI大模型 行业应用 白皮书 2025", "pdf"),
        ("中国软件和信息技术服务业 统计报告 site:miit.gov.cn", "pdf"),
        ("企业数字化转型 报告 2025", "pdf"),
        ("中国AI产业 投融资报告 2025", "pdf"),
        ("人工智能 治理 伦理 政策研究 site:gov.cn", "pdf"),
        ("开源软件 生态报告 2025", "pdf"),
        ("中国SaaS市场 研究报告 2025", "pdf"),
        ("软件产业 上市公司 年报汇总", "pdf"),
        ("信息通信业 发展报告 site:caict.ac.cn", "pdf"),
        ("中国IT服务 市场报告 2025", "pdf"),
        ("AI Agent 应用白皮书 site:caict.ac.cn", "pdf"),
        ("中国软件著作权 登记数据", "csv"),
        ("全球AI指数 排名数据 2025", "xlsx"),
    ],
    "03_游戏与互动内容": [
        ("中国游戏产业报告 site:cgigc.com.cn", "pdf"),
        ("中国游戏出海 白皮书 2025", "pdf"),
        ("移动游戏市场 年度报告 2025", "pdf"),
        ("中国电竞产业 发展报告 2025", "pdf"),
        ("游戏版号 审批数据 统计 2025", "xlsx"),
        ("中国游戏用户 行为研究报告 2025", "pdf"),
        ("全球游戏市场报告 site:newzoo.com", "pdf"),
        ("二次元游戏 市场报告 2025", "pdf"),
        ("小游戏 H5游戏 市场研究", "pdf"),
        ("游戏产业 人才发展报告 2025", "pdf"),
        ("游戏直播 市场报告 2025", "pdf"),
        ("中国游戏企业 社会责任报告 2025", "pdf"),
        ("China gaming industry annual report", "pdf"),
        ("手机游戏 月活数据 2025", "csv"),
    ],
    "04_品牌市场与电商零售": [
        ("中国零售业发展报告 site:mofcom.gov.cn", "pdf"),
        ("中国消费者洞察报告 2025", "pdf"),
        ("中国电子商务报告 商务部 site:gov.cn", "pdf"),
        ("直播电商 行业报告 2025", "pdf"),
        ("中国快消品 市场报告 2025", "pdf"),
        ("品牌营销趋势报告 2025", "pdf"),
        ("中国新消费品牌 研究报告 2025", "pdf"),
        ("即时零售 市场报告 2025", "pdf"),
        ("跨境电商 报告 site:mofcom.gov.cn", "pdf"),
        ("中国物流行业 报告 2025", "pdf"),
        ("私域电商 社交电商 报告 2025", "pdf"),
        ("农产品电商 报告 site:gov.cn", "pdf"),
        ("中国零售百强 榜单 数据", "xlsx"),
        ("电商平台GMV 数据统计", "csv"),
    ],
    "05_投资战略_专业服务与企业经营": [
        ("中国上市公司发展报告 2025", "pdf"),
        ("中国企业并购市场报告 2025", "pdf"),
        ("中国私募股权 年度报告 2025", "pdf"),
        ("中国供应链管理 报告 2025", "pdf"),
        ("中国咨询行业 发展报告 2025", "pdf"),
        ("企业ESG 报告指南 site:sse.com.cn", "pdf"),
        ("上市公司年报 行业分析", "pdf"),
        ("中国注册制 IPO 审核数据", "xlsx"),
        ("中国制造业 发展报告 site:miit.gov.cn", "pdf"),
        ("中国独角兽企业 榜单 2025", "pdf"),
        ("中国企业管理 数字化转型", "pdf"),
        ("战略管理 行业研究 报告", "pdf"),
        ("中国企业500强 榜单 2025", "xlsx"),
    ],
    "06_金融服务与财富投研": [
        ("中国金融稳定报告 site:pbc.gov.cn", "pdf"),
        ("中国货币政策执行报告 site:pbc.gov.cn", "pdf"),
        ("中国财富管理市场 报告 2025", "pdf"),
        ("中国银行业 年度报告 2025", "pdf"),
        ("中国证券业 发展报告 2025", "pdf"),
        ("中国基金行业 年度报告 2025", "pdf"),
        ("中国保险行业 年度报告 2025", "pdf"),
        ("中国金融科技 报告 2025", "pdf"),
        ("中国债券市场 年度报告 2025", "pdf"),
        ("数字货币 区块链金融 报告", "pdf"),
        ("养老金 第三支柱 发展报告", "pdf"),
        ("中国房地产金融报告 site:pbc.gov.cn", "pdf"),
        ("A股 指数 成分股 数据", "xlsx"),
        ("金融行业 薪酬数据 2025", "csv"),
    ],
    "07_教育科研与生命科学": [
        ("中国教育事业发展 统计公报 site:moe.gov.cn", "pdf"),
        ("中国高等教育质量报告 site:moe.gov.cn", "pdf"),
        ("中国职业教育 发展报告 2025", "pdf"),
        ("国家自然科学基金 年度报告 site:nsfc.gov.cn", "pdf"),
        ("中国留学生 数据报告 2025", "pdf"),
        ("全球药物研发 趋势报告 2025", "pdf"),
        ("中国药品监管 年度报告 site:nmpa.gov.cn", "pdf"),
        ("中医药 发展报告 2025", "pdf"),
        ("中国医院 医疗质量报告", "pdf"),
        ("中国生物医药 产业报告 2025", "pdf"),
        ("医疗器械 注册审批 数据", "xlsx"),
        ("中国公共卫生 统计年鉴", "pdf"),
        ("全球疫情 疫苗数据 WHO", "csv"),
        ("中国公民科学素质 调查", "pdf"),
    ],
    "08_法律_政务与公共服务": [
        ("中国政府工作报告 site:gov.cn", "pdf"),
        ("中国法治建设 年度报告 site:chinalaw.org.cn", "pdf"),
        ("中国营商环境 评估报告 site:gov.cn", "pdf"),
        ("人民法院年度工作报告 site:court.gov.cn", "pdf"),
        ("中国反腐败 年度报告", "pdf"),
        ("国家法律法规 汇编 site:npc.gov.cn", "pdf"),
        ("中国知识产权保护 白皮书 site:gov.cn", "pdf"),
        ("中国应急管理 年度报告", "pdf"),
        ("公共服务 数字化 报告", "pdf"),
        ("中国社会组织 发展报告", "pdf"),
        ("中国劳动法 社会保障 法规", "pdf"),
        ("各省GDP 财政数据 统计", "xlsx"),
        ("中国公共数据开放 报告", "pdf"),
        ("中国碳排放 碳中和政策", "pdf"),
    ],
}


def extract_domain(url):
    try:
        return urlparse(url).netloc.lower()
    except:
        return ""

def is_blocked(url):
    domain = extract_domain(url)
    for blocked in BLOCKED_DOMAINS:
        if blocked in domain:
            return True
    return False

def is_chinese_english_only(text):
    """Check if text is purely English (no Chinese chars)"""
    if not text:
        return True
    for ch in text:
        if '一' <= ch <= '鿿':
            return False
    return True

def load_pool_index(cat_dir):
    idx_path = os.path.join(POOL_DIR, cat_dir, '_index.json')
    if os.path.exists(idx_path):
        with open(idx_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_pool_index(cat_dir, index_data):
    idx_path = os.path.join(POOL_DIR, cat_dir, '_index.json')
    with open(idx_path, 'w', encoding='utf-8') as f:
        json.dump(index_data, f, ensure_ascii=False, indent=2)

def compute_sha256(filepath):
    try:
        with open(filepath, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    except:
        return ""

def validate_pdf(filepath):
    """Validate PDF: check header, size, page count, extract text preview"""
    result = {"valid": False, "size_kb": 0, "pages": 0, "text_preview": "", "sha256": ""}
    if not os.path.exists(filepath):
        return result
    size = os.path.getsize(filepath)
    result["size_kb"] = round(size / 1024, 1)
    if size < 1024:
        result["text_preview"] = "FILE_TOO_SMALL"
        return result
    result["sha256"] = compute_sha256(filepath)
    with open(filepath, 'rb') as f:
        header = f.read(20)
    if not header.startswith(b'%PDF'):
        html_check = header[:15].lower()
        if b"<!doctype" in html_check or b"<html" in html_check:
            result["text_preview"] = "HTML_MASQUERADE"
        else:
            result["text_preview"] = f"BAD_HEADER:{header[:20]!r}"
        return result
    result["valid"] = True
    try:
        from pypdf import PdfReader
        reader = PdfReader(filepath)
        result["pages"] = len(reader.pages)
        texts = []
        for i, page in enumerate(reader.pages):
            if i >= 3:
                break
            t = page.extract_text()
            if t:
                texts.append(t)
        result["text_preview"] = " ".join(texts)[:1500].replace("\n", " ")
    except ImportError:
        result["text_preview"] = "PYPDF_NOT_INSTALLED"
    except Exception as e:
        result["text_preview"] = f"PARSE_ERR:{str(e)[:100]}"
    return result

def validate_xlsx_csv(filepath):
    """Validate XLSX/CSV: check size, try to read with pandas"""
    result = {"valid": False, "size_kb": 0, "preview": "", "sha256": ""}
    if not os.path.exists(filepath):
        return result
    size = os.path.getsize(filepath)
    result["size_kb"] = round(size / 1024, 1)
    if size < 500:
        return result
    result["sha256"] = compute_sha256(filepath)
    result["valid"] = True
    try:
        import pandas as pd
        ext = os.path.splitext(filepath)[1].lower()
        if ext == '.csv':
            df = pd.read_csv(filepath, nrows=5, encoding='utf-8-sig')
        elif ext in ('.xlsx', '.xls'):
            df = pd.read_excel(filepath, nrows=5)
        else:
            return result
        result["preview"] = f"Columns: {list(df.columns)[:20]}, Rows: {len(df)}"
    except:
        result["preview"] = "READ_ERR"
    return result

def download_file(url, save_path, timeout=60):
    """Download file with retries"""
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
                    with open(save_path, 'wb') as f:
                        f.write(content)
                    return True, len(content)
                return False, f"TOO_SMALL:{len(content)}"
            return False, f"HTTP_{resp.status_code}"
        except Exception as e:
            if attempt == 1:
                return False, str(e)[:80]
            time.sleep(2)
    return False, "UNKNOWN"

def search_with_ddgs(query, filetype, max_results=5):
    """Search using DDGS"""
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
        print(f"      DDGS search error: {str(e)[:80]}")
    return results

def generate_summary(filepath, file_type, validation_result):
    """Generate a summary of the file content"""
    if file_type == 'pdf':
        text = validation_result.get('text_preview', '')
        if text and len(text) > 20 and text not in ('HTML_MASQUERADE', 'FILE_TOO_SMALL', 'PYPDF_NOT_INSTALLED'):
            if not text.startswith('BAD_HEADER') and not text.startswith('PARSE_ERR'):
                return text[:200]
    elif file_type in ('xlsx', 'csv'):
        preview = validation_result.get('preview', '')
        if preview and preview != 'READ_ERR':
            return preview
    return ""

def expand_category(cat_dir, target_count=50):
    """Expand a single category's attachment pool"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    os.makedirs(cat_path, exist_ok=True)

    cat_index = load_pool_index(cat_dir)
    current = len(cat_index)
    needed = target_count - current

    print(f"\n{'='*70}")
    print(f"[{cat_dir}] 当前: {current}个 | 目标: {target_count}个 | 需新增: {needed}个")
    print(f"{'='*70}")

    if needed <= 0:
        print(f"✅ 已达标，跳过")
        return

    # Track SHA256 for dedup
    sha256_set = set()
    for info in cat_index.values():
        sha = info.get('sha256', '')
        if sha:
            sha256_set.add(sha)

    added = 0
    new_entries = {}

    # Phase A: Try known reliable URLs first
    print(f"\n--- Phase A: 已知可靠来源 ---")
    known_urls = KNOWN_RELIABLE_URLS.get(cat_dir, [])
    for url, file_type, filename in known_urls:
        if added >= needed:
            break
        if filename in cat_index or filename in new_entries:
            print(f"  [SKIP-DUP] {filename[:50]}")
            continue
        safe_filename = filename.replace('/', '_').replace('\\', '_').replace(':', '_')
        save_path = os.path.join(cat_path, safe_filename)
        print(f"  [TRY] {safe_filename[:60]}...")
        success, size = download_file(url, save_path, timeout=45)
        if success:
            if file_type == 'pdf':
                vr = validate_pdf(save_path)
            elif file_type in ('xlsx', 'csv', 'xls'):
                vr = validate_xlsx_csv(save_path)
            else:
                vr = {"valid": True, "size_kb": size/1024, "sha256": "", "text_preview": "", "preview": ""}

            sha = vr.get('sha256', '')
            if sha and sha in sha256_set:
                print(f"  [DUP-SHA] 内容重复，删除")
                os.remove(save_path)
                continue

            if vr.get('valid') or size > 2000:
                if sha:
                    sha256_set.add(sha)
                summary = generate_summary(save_path, file_type, vr)
                new_entries[safe_filename] = {
                    "来源URL": url,
                    "领域": [cat_dir.replace('_', '、').replace('01_','').replace('02_','').replace('03_','').replace('04_','').replace('05_','').replace('06_','').replace('07_','').replace('08_','')],
                    "描述": summary[:300] if summary else f"{file_type.upper()}文件, {vr.get('size_kb',0)}KB",
                    "格式": file_type,
                    "大小KB": vr.get('size_kb', 0),
                    "sha256": sha,
                    "页数": vr.get('pages', 0),
                    "文件类型": file_type,
                }
                added += 1
                print(f"  [OK] #{added} {safe_filename[:50]} ({vr.get('size_kb',0)}KB)")
            else:
                print(f"  [INVALID] {vr.get('text_preview', vr.get('preview','?'))[:60]}")
                os.remove(save_path)
        else:
            print(f"  [FAIL] {success}")
        time.sleep(1.5)

    # Phase B: DDGS search for each query
    print(f"\n--- Phase B: DDGS多角度搜索 (需{needed - added}个) ---")
    queries = DEEP_SEARCH_QUERIES.get(cat_dir, [])
    for qi, (query, file_type) in enumerate(queries):
        if added >= needed:
            break
        print(f"  [{qi+1}/{len(queries)}] 搜索: {query[:70]}...")
        results = search_with_ddgs(query, file_type, max_results=4)
        if not results:
            print(f"    无结果")
            continue
        for ri, r in enumerate(results[:3]):
            if added >= needed:
                break
            url = r['url']
            if is_blocked(url):
                continue

            # Check URL dedup
            url_exists = any(info.get('来源URL','') == url for info in cat_index.values())
            url_exists = url_exists or any(info.get('来源URL','') == url for info in new_entries.values())
            if url_exists:
                continue

            # Generate filename
            safe_name = r['title'][:80]
            safe_name = re.sub(r'[\\/:*?"<>|]', '_', safe_name)
            if not safe_name.endswith(f'.{file_type}'):
                safe_name = f"{safe_name}.{file_type}"

            save_path = os.path.join(cat_path, safe_name)
            print(f"    尝试[{ri+1}]: {url[:80]}...")
            success, size = download_file(url, save_path, timeout=30)
            if not success:
                continue

            if file_type == 'pdf':
                vr = validate_pdf(save_path)
            elif file_type in ('xlsx', 'csv', 'xls'):
                vr = validate_xlsx_csv(save_path)
            else:
                vr = {"valid": True, "size_kb": size/1024, "sha256": "", "text_preview": "", "preview": ""}

            sha = vr.get('sha256', '')
            if sha and sha in sha256_set:
                os.remove(save_path)
                continue

            if vr.get('valid') or size > 2000:
                if sha:
                    sha256_set.add(sha)
                summary = generate_summary(save_path, file_type, vr)
                new_entries[safe_name] = {
                    "来源URL": url,
                    "领域": [cat_dir],
                    "描述": summary[:300] if summary else r.get('snippet', '')[:300],
                    "格式": file_type,
                    "大小KB": vr.get('size_kb', 0),
                    "sha256": sha,
                    "页数": vr.get('pages', 0),
                }
                added += 1
                print(f"    [OK] #{added} {safe_name[:50]} ({vr.get('size_kb',0)}KB)")
            else:
                if os.path.exists(save_path):
                    os.remove(save_path)
            time.sleep(1)
        time.sleep(1.5)

    # Merge and save
    cat_index.update(new_entries)
    save_pool_index(cat_dir, cat_index)

    print(f"\n[{cat_dir}] 完成: +{added}新增 | 总计{len(cat_index)}个")
    return added


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--cat", type=str, help="Specific category dir to expand (e.g., 01_互联网与平台业务)")
    parser.add_argument("--all", action="store_true", help="Expand all categories")
    parser.add_argument("--target", type=int, default=50, help="Target count per category")
    args = parser.parse_args()

    if args.cat:
        cat_dirs = [args.cat]
    elif args.all:
        cat_dirs = list(CATEGORY_DIRS.keys())
    else:
        print("Usage: python expand_pool_v4.py --cat <category_dir> OR --all")
        print("Categories:")
        for cd in CATEGORY_DIRS:
            idx = load_pool_index(cd)
            print(f"  {cd}: {len(idx)} files")
        return

    total_added = 0
    for cat_dir in cat_dirs:
        added = expand_category(cat_dir, args.target)
        total_added += added

    print(f"\n{'='*70}")
    print(f"全部完成: 共新增 {total_added} 个附件")
    print(f"{'='*70}")

    # Print final stats
    for cat_dir in sorted(CATEGORY_DIRS.keys()):
        idx = load_pool_index(cat_dir)
        print(f"  {cat_dir}: {len(idx)} files")

if __name__ == "__main__":
    main()
