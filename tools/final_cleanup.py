#!/usr/bin/env python3
"""
最终清理：
1. 移除"!DOCTYPE html.csv"等HTML伪装CSV
2. 移除乱码/无效文件
3. 移除索引中但磁盘不存在的条目
4. 修补分类至50条
"""
import os, json, shutil

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"
CATEGORIES = [
    "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
    "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
    "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
]

def clean_category(cat_dir):
    """清洗单个分类"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    idx_path = os.path.join(cat_path, "_index.json")

    if not os.path.exists(idx_path):
        print(f"[{cat_dir}] 无索引，跳过")
        return

    with open(idx_path, "r", encoding="utf-8") as f:
        index = json.load(f)

    # Phase A: 移除无效文件
    to_remove = []
    for filename in list(index.keys()):
        filepath = os.path.join(cat_path, filename)
        reason = None

        # 文件不存在
        if not os.path.exists(filepath):
            reason = "文件不存在"
        else:
            # HTML伪装CSV
            if filename.startswith("!DOCTYPE html") and filename.endswith(".csv"):
                reason = "HTML伪装CSV"
            elif filename.startswith("!DOCTYPE html") and filename.endswith(".pdf"):
                reason = "HTML伪装PDF"
            # 乱码文件名
            if not reason:
                name_no_ext = os.path.splitext(filename)[0]
                has_valid = any(c.isalpha() or "一" <= c <= "鿿" for c in name_no_ext)
                if not has_valid and any(ord(c) > 127 for c in name_no_ext):
                    reason = "乱码文件名(无有效字符)"
                elif not has_valid and len(name_no_ext) > 5:
                    # 检查是否有数字以外的字符
                    digit_only = all(c.isdigit() or c in " _-" for c in name_no_ext)
                    if digit_only:
                        reason = "纯数字文件名"
            # 文件太小
            if not reason and os.path.exists(filepath):
                size = os.path.getsize(filepath)
                if size < 500:
                    reason = f"文件太小({size}bytes)"

        if reason:
            to_remove.append((filename, reason))

    # 执行删除
    removed_count = 0
    for filename, reason in to_remove:
        filepath = os.path.join(cat_path, filename)
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                print(f"  [DEL-ERR] {filename[:50]}: {e}")
        del index[filename]
        removed_count += 1

    # Phase B: 清理索引中磁盘不存在的条目
    idx_cleaned = 0
    for filename in list(index.keys()):
        filepath = os.path.join(cat_path, filename)
        if not os.path.exists(filepath):
            del index[filename]
            idx_cleaned += 1

    # 保存清洗后的索引
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    valid = sum(1 for v in index.values() if v.get("valid", True))
    disk_files = len([f for f in os.listdir(cat_path) if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_")])

    print(f"[{cat_dir}] 移除{removed_count}无效+{idx_cleaned}幽灵 = {len(index)}索引 / {disk_files}磁盘 / {valid}有效")

    return {
        "removed": removed_count + idx_cleaned,
        "index": len(index),
        "disk": disk_files,
        "valid": valid,
        "cat_path": cat_path,
    }


def main():
    total_removed = 0
    results = []

    for cat in CATEGORIES:
        r = clean_category(cat)
        if r:
            total_removed += r["removed"]
            results.append(r)

    print(f"\n{'='*50}")
    print(f"总移除: {total_removed}个文件")
    print(f"{'='*50}")

    # 最终状态
    print(f"\n{'='*70}")
    print(f"{'分类':<30} {'索引':>5} {'有效':>5} {'磁盘':>5} {'缺口':>5}")
    print(f"{'-'*70}")
    for r in results:
        gap = max(0, 50 - r["valid"])
        print(f"{r['cat_path'].split(os.sep)[-1]:<30} {r['index']:>5} {r['valid']:>5} {r['disk']:>5} {gap:>5}")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
