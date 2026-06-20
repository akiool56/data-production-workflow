"""
附件池批量扩充 v2 - 使用 ddgs 搜索 + GitHub开放数据
所有文件来自真实可验证来源
"""
import os
import json
import requests
import time
import shutil
from pathlib import Path
from ddgs import DDGS

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"
INDEX_PATH = os.path.join(POOL_DIR, "附件池索引.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

def load_index():
    if os.path.exists(INDEX_PATH):
        with open(INDEX_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_index(index):
    with open(INDEX_PATH, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

def download(url, filename, timeout=60):
    path = os.path.join(POOL_DIR, filename)
    if os.path.exists(path):
        print(f"  [SKIP] 已存在")
        return path, os.path.getsize(path)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if resp.status_code == 200 and len(resp.content) > 1000:
            with open(path, 'wb') as f:
                f.write(resp.content)
            size_kb = len(resp.content) / 1024
            print(f"  [OK] {size_kb:.0f}KB")
            return path, len(resp.content)
        else:
            print(f"  [FAIL] HTTP {resp.status_code} size={len(resp.content)}")
            return None, 0
    except Exception as e:
        print(f"  [FAIL] {e}")
        return None, 0

def search_downloadable(query, filetype, max_results=5):
    """用 ddgs 搜索可下载文件"""
    results = []
    full_query = f"{query} filetype:{filetype}"
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(full_query, max_results=max_results):
                url = r.get("href", "")
                title = r.get("title", "")
                if url and any(url.lower().endswith(ext) for ext in [f'.{filetype}', f'.{filetype}x']):
                    results.append({"title": title, "url": url, "snippet": r.get("body", "")[:150]})
    except Exception as e:
        print(f"    搜索异常: {e}")
    return results

# ============================================================
# GitHub开放数据集 (原始CSV, 免费可商用)
# ============================================================
GITHUB_DATASETS = [
    {
        "url": "https://raw.githubusercontent.com/datasets/imf-weo/main/data/imf-weo.csv",
        "filename": "IMF_世界经济展望_1980-2025.csv",
        "domains": ["金融服务与财富投研", "投资战略、专业服务与企业经营"],
        "desc": "IMF世界经济展望数据库，含GDP/通胀/失业/贸易1980-2025",
    },
    {
        "url": "https://raw.githubusercontent.com/owid/owid-datasets/master/datasets/World%20Bank%20-%20World%20Development%20Indicators/World%20Bank%20-%20World%20Development%20Indicators.csv",
        "filename": "WorldBank_WDI_全球发展指标.csv",
        "domains": ["投资战略、专业服务与企业经营", "金融服务与财富投研", "教育科研与生命科学"],
        "desc": "世界银行世界发展指标(WDI)，含1400+指标200+国家多年数据",
    },
]

# ============================================================
# 各领域搜索关键词 (用ddgs找真实可下载文件)
# ============================================================
SEARCH_TASKS = [
    # 互联网与平台业务
    {"query": "中国互联网发展统计报告 CNNIC 2025 PDF", "ftype": "pdf", "cat": "互联网与平台业务"},
    {"query": "中国电子商务报告 商务部 2024 2025 PDF", "ftype": "pdf", "cat": "互联网与平台业务"},
    # 科技软件与AI
    {"query": "中国人工智能发展报告 2025 PDF 下载", "ftype": "pdf", "cat": "科技软件与AI工作流"},
    {"query": "中国软件和信息服务业 年度报告 2025 PDF", "ftype": "pdf", "cat": "科技软件与AI工作流"},
    # 游戏与互动内容
    {"query": "中国游戏出海 白皮书 2025 PDF 下载", "ftype": "pdf", "cat": "游戏与互动内容"},
    {"query": "全球电竞市场报告 2025 PDF 下载", "ftype": "pdf", "cat": "游戏与互动内容"},
    # 品牌市场与电商零售
    {"query": "中国直播电商 市场报告 2025 PDF", "ftype": "pdf", "cat": "品牌市场与电商零售"},
    {"query": "中国消费趋势报告 2025 麦肯锡 尼尔森 PDF", "ftype": "pdf", "cat": "品牌市场与电商零售"},
    # 投资战略/专业服务/企业经营
    {"query": "中国企业并购 年度报告 2025 PDF 下载", "ftype": "pdf", "cat": "投资战略、专业服务与企业经营"},
    {"query": "中国上市公司 ESG 报告 2025 PDF 下载", "ftype": "pdf", "cat": "投资战略、专业服务与企业经营"},
    # 金融服务与财富投研
    {"query": "中国财富管理市场 报告 2025 PDF 下载", "ftype": "pdf", "cat": "金融服务与财富投研"},
    {"query": "中国私募基金 年度报告 2025 PDF", "ftype": "pdf", "cat": "金融服务与财富投研"},
    {"query": "全球股票市场 S&P500 成分股 2025 CSV", "ftype": "csv", "cat": "金融服务与财富投研"},
    # 教育科研与生命科学
    {"query": "中国高等教育 质量报告 2025 PDF 教育部", "ftype": "pdf", "cat": "教育科研与生命科学"},
    {"query": "全球药物研发 趋势报告 2025 PDF 下载", "ftype": "pdf", "cat": "教育科研与生命科学"},
    # 法律/政务与公共服务
    {"query": "中国法治建设 年度报告 2025 PDF 下载", "ftype": "pdf", "cat": "法律、政务与公共服务"},
    {"query": "中国营商环境报告 2025 世界银行 PDF 下载", "ftype": "pdf", "cat": "法律、政务与公共服务"},
    # 额外: XLSX/CSV 格式
    {"query": "行业薪酬报告 2025 中国 XLSX 下载", "ftype": "xlsx", "cat": "品牌市场与电商零售"},
    {"query": "全球碳排放数据 2024 2025 CSV 下载", "ftype": "csv", "cat": "教育科研与生命科学"},
]


def main():
    print("=" * 60)
    print("  附件池批量扩充 v2 - ddgs搜索 + GitHub开放数据")
    print("=" * 60)

    index = load_index()
    print(f"\n当前池子: {len(index)} 个文件\n")

    added = 0
    failed = 0

    # 1. GitHub开放数据集
    print("--- GitHub开放数据集 ---")
    for ds in GITHUB_DATASETS:
        print(f"[GITHUB] {ds['desc'][:60]}...")
        path, size = download(ds['url'], ds['filename'])
        if path and ds['filename'] not in index:
            index[ds['filename']] = {
                "来源URL": ds['url'],
                "领域": ds['domains'],
                "描述": ds['desc'],
            }
            added += 1
        time.sleep(0.5)

    # 2. ddgs搜索下载
    print(f"\n--- ddgs搜索下载 ({len(SEARCH_TASKS)}个任务) ---")
    for i, task in enumerate(SEARCH_TASKS):
        print(f"\n[{i+1}/{len(SEARCH_TASKS)}] {task['query'][:60]}... ({task['ftype']})")
        results = search_downloadable(task['query'], task['ftype'], max_results=5)
        if not results:
            print(f"  无结果")
            continue

        downloaded = False
        for r in results[:3]:  # 尝试前3个
            url = r['url']
            # 生成安全文件名
            safe_title = r['title'][:60].replace('/', '_').replace('\\', '_').replace(':', '_').replace('*', '_')
            ext = task['ftype']
            if not safe_title.endswith(f'.{ext}'):
                safe_title = f"{safe_title}.{ext}"

            # 检查URL是否已存在于索引
            if any(info.get('来源URL', '') == url for info in index.values()):
                print(f"  [DUP] URL已存在: {url[:80]}")
                continue

            print(f"  尝试: {url[:100]}...")
            path, size = download(url, safe_title)
            if path and safe_title not in index:
                index[safe_title] = {
                    "来源URL": url,
                    "领域": [task['cat']],
                    "描述": r.get('snippet', task['query']),
                }
                added += 1
                downloaded = True
                break
            time.sleep(1)

        if not downloaded:
            # 记录搜索结果作为备用
            if results:
                best = results[0]
                print(f"  [备选] 未下载但可手动获取: {best['url'][:100]}")
            failed += 1

        time.sleep(1)  # 搜索间隔

    save_index(index)

    print(f"\n{'=' * 60}")
    print(f"  完成: +{added}新增 | {failed}搜索未成功")
    print(f"  池子总计: {len(index)} 个文件")
    print(f"{'=' * 60}")

    # 列出所有文件
    print("\n当前附件池完整清单:")
    for fname, info in index.items():
        fpath = os.path.join(POOL_DIR, fname)
        exists = os.path.exists(fpath)
        size_kb = os.path.getsize(fpath) / 1024 if exists else 0
        marker = "" if exists else " [缺失!]"
        print(f"  [{size_kb:.0f}KB]{marker} {fname}")
        print(f"         来源: {info.get('来源URL', '')[:120]}")

if __name__ == "__main__":
    main()
