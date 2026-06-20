#!/usr/bin/env python3
"""Categorize existing attachments into 8 sub-pools"""
import os, json, shutil

POOL = r'C:\Users\31085\Desktop\数据生产工作流\attachments_pool'
INDEX_PATH = os.path.join(POOL, '附件池索引.json')

with open(INDEX_PATH, 'r', encoding='utf-8') as f:
    index = json.load(f)

CATEGORY_MAP = {
    '互联网与平台业务': '01_互联网与平台业务',
    '科技软件与AI工作流': '02_科技软件与AI工作流',
    '游戏与互动内容': '03_游戏与互动内容',
    '品牌市场与电商零售': '04_品牌市场与电商零售',
    '投资战略、专业服务与企业经营': '05_投资战略_专业服务与企业经营',
    '金融服务与财富投研': '06_金融服务与财富投研',
    '教育科研与生命科学': '07_教育科研与生命科学',
    '法律、政务与公共服务': '08_法律_政务与公共服务',
    '房地产与大宗资产': '08_法律_政务与公共服务',
    '数字经济': '02_科技软件与AI工作流',
    '个人金融与理财投资': '06_金融服务与财富投研',
}

cat_index = {}
cat_counts = {}

for fname, info in index.items():
    src = os.path.join(POOL, fname)
    if not os.path.exists(src):
        print(f'[MISS] {fname}')
        continue

    domains = info.get('领域', [])
    primary = domains[0] if domains else None
    target_dir = CATEGORY_MAP.get(primary)

    if not target_dir:
        print(f'[WARN] Unknown: {primary} -> {fname}')
        continue

    dst_dir = os.path.join(POOL, target_dir)
    dst = os.path.join(dst_dir, fname)

    if not os.path.exists(dst):
        shutil.copy2(src, dst)

    if target_dir not in cat_index:
        cat_index[target_dir] = {}
        cat_counts[target_dir] = 0

    cat_index[target_dir][fname] = info
    cat_counts[target_dir] += 1
    print(f'[{target_dir}] {fname[:70]}')

# Save per-category indices
for cat_dir, cat_data in cat_index.items():
    idx_path = os.path.join(POOL, cat_dir, '_index.json')
    with open(idx_path, 'w', encoding='utf-8') as f:
        json.dump(cat_data, f, ensure_ascii=False, indent=2)

print()
print('='*60)
print('Per-category counts:')
for cat_dir in sorted(cat_counts.keys()):
    print(f'  {cat_dir}: {cat_counts[cat_dir]} files')
print(f'  TOTAL: {sum(cat_counts.values())}')
print()

# Show targets
for cat_dir in sorted(cat_counts.keys()):
    need = 50 - cat_counts[cat_dir]
    if need > 0:
        print(f'  {cat_dir}: NEED {need} MORE (have {cat_counts[cat_dir]}, target 50)')
