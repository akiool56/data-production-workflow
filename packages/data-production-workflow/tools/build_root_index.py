#!/usr/bin/env python3
"""从各分类_index.json构建根级附件池索引"""
import os, json

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"
CATEGORIES = [
    "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
    "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
]

# 分类名→领域标签映射
CAT_LABELS = {
    "01_互联网与平台业务": "互联网与平台业务",
    "02_科技软件与AI工作流": "科技软件与AI工作流",
    "03_游戏与互动内容": "游戏与互动内容",
    "04_品牌市场与电商零售": "品牌市场与电商零售",
    "05_投资战略_专业服务与企业经营": "投资战略_专业服务与企业经营",
    "06_金融服务与财富投研": "金融服务与财富投研",
    "07_教育科研与生命科学": "教育科研与生命科学",
    "08_法律_政务与公共服务": "法律_政务与公共服务",
}

combined = {}

for cat in CATEGORIES:
    idx_path = os.path.join(POOL_DIR, cat, "_index.json")
    if not os.path.exists(idx_path):
        continue

    with open(idx_path, "r", encoding="utf-8") as f:
        idx = json.load(f)

    for filename, info in idx.items():
        if not info.get("valid", True):
            continue
        combined[filename] = {
            "领域": [CAT_LABELS.get(cat, cat)],
            "格式": info.get("格式", ""),
            "大小KB": info.get("大小KB", 0),
            "描述": info.get("内容标题", info.get("描述", ""))[:200],
            "分类目录": cat,
        }
        src_url = info.get("来源URL", "")
        if src_url:
            combined[filename]["来源URL"] = src_url

# 保存根级索引
root_idx_path = os.path.join(POOL_DIR, "附件池索引.json")
with open(root_idx_path, "w", encoding="utf-8") as f:
    json.dump(combined, f, ensure_ascii=False, indent=2)

print(f"根级附件池索引已更新: {len(combined)}个附件")
print(f"保存至: {root_idx_path}")
