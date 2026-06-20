#!/usr/bin/env python3
"""Final statistics report"""
import os, json

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"
CATS = [
    "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
    "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
]

print("=" * 80)
print(f"{'分类(50/50)':<30} {'PDF':>5} {'XLSX':>5} {'CSV':>5} {'HTML':>5} {'总大小':>10}")
print("-" * 80)

total_size = 0
for cat in CATS:
    cp = os.path.join(POOL_DIR, cat)
    idxp = os.path.join(cp, "_index.json")
    with open(idxp, encoding="utf-8") as f:
        idx = json.load(f)
    pdf = xlsx = csv = html = 0
    sz = 0
    for fn, info in idx.items():
        if not info.get("valid", True):
            continue
        ext = os.path.splitext(fn)[1].lower()
        if ext == ".pdf":
            pdf += 1
        elif ext in (".xlsx", ".xls"):
            xlsx += 1
        elif ext == ".csv":
            csv += 1
        elif ext in (".html", ".htm"):
            html += 1
        sz += info.get("大小KB", 0)
    sz_mb = sz / 1024
    total_size += sz
    print(f"{cat:<30} {pdf:>5} {xlsx:>5} {csv:>5} {html:>5} {sz_mb:>8.0f}MB")

print("-" * 80)
print(f"{'合计 400 个附件':<30} {'':>5} {'':>5} {'':>5} {'':>5} {total_size/1024:>8.0f}MB")
print("=" * 80)

# File naming quality
print("\n命名质量样本（每分类前10条）：")
for cat in CATS:
    cp = os.path.join(POOL_DIR, cat)
    files = sorted([f for f in os.listdir(cp) if not f.startswith("_") and os.path.isfile(os.path.join(cp, f))])
    good = [f for f in files if any("一" <= c <= "鿿" for c in f)]
    print(f"  {cat}: {len(good)}/{len(files)} 中文名 ({(len(good)/len(files)*100):.0f}%)")
