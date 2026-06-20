#!/usr/bin/env python3
"""最终验证：检查所有分类的附件数量和命名质量"""
import os, json

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"
CATEGORIES = [
    "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
    "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
]

print("=" * 70)
print(f"{'分类':<30} {'索引':>5} {'有效':>5} {'磁盘文件':>8} {'PDF':>5} {'XLSX':>5} {'CSV':>5} {'HTML':>5}")
print("-" * 70)

total_all = 0
for cat in CATEGORIES:
    cat_path = os.path.join(POOL_DIR, cat)
    idx_path = os.path.join(cat_path, "_index.json")

    idx = {}
    if os.path.exists(idx_path):
        with open(idx_path, "r", encoding="utf-8") as f:
            idx = json.load(f)

    valid = sum(1 for v in idx.values() if v.get("valid", True))

    disk_files = [f for f in os.listdir(cat_path) if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_")]

    pdf = sum(1 for f in disk_files if f.lower().endswith(".pdf"))
    xlsx = sum(1 for f in disk_files if f.lower().endswith((".xlsx", ".xls")))
    csv = sum(1 for f in disk_files if f.lower().endswith(".csv"))
    html = sum(1 for f in disk_files if f.lower().endswith((".html", ".htm")))

    print(f"{cat:<30} {len(idx):>5} {valid:>5} {len(disk_files):>8} {pdf:>5} {xlsx:>5} {csv:>5} {html:>5}")
    total_all += len(disk_files)

print("-" * 70)
print(f"{'总计':<30} {total_all:>5}")
print("=" * 70)

# Check naming quality
print("\n文件命名质量检查（前20条异常）：")
bad_names = 0
for cat in CATEGORIES:
    cat_path = os.path.join(POOL_DIR, cat)
    for f in sorted(os.listdir(cat_path)):
        if f.startswith("_") or not os.path.isfile(os.path.join(cat_path, f)):
            continue
        garbled = False
        name_no_ext = os.path.splitext(f)[0]
        chinese_count = sum(1 for c in name_no_ext if "一" <= c <= "鿿")
        total_chars = len(name_no_ext.replace(" ", "").replace("_", "").replace("-", ""))
        if total_chars > 5 and chinese_count == 0:
            alpha_ratio = sum(1 for c in name_no_ext if c.isalpha()) / max(len(name_no_ext), 1)
            if alpha_ratio < 0.3:
                garbled = True
        if "!" in f or "#" in f or "%" in f:
            garbled = True
        if garbled:
            if bad_names < 20:
                size = os.path.getsize(os.path.join(cat_path, f))
                print(f"  ⚠ [{cat}] {f[:70]} ({size//1024}KB)")
            bad_names += 1

print(f"\n可疑命名文件总计: {bad_names}个")

# Summary per category
print("\n分类详情（最新文件样本）：")
for cat in CATEGORIES:
    cat_path = os.path.join(POOL_DIR, cat)
    files = sorted([f for f in os.listdir(cat_path) if not f.startswith("_") and os.path.isfile(os.path.join(cat_path, f))])
    if files:
        print(f"\n  {cat} ({len(files)}文件):")
        for f in files[-5:]:
            sz = os.path.getsize(os.path.join(cat_path, f)) // 1024
            has_cn = any("一" <= c <= "鿿" for c in f)
            marker = "✓" if has_cn else "EN"
            print(f"    {marker} {f[:65]} ({sz}KB)")
