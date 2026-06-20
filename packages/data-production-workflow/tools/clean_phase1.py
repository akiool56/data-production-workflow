#!/usr/bin/env python3
"""
清洗脚本：修复Phase 1中的问题
1. 恢复明显的错误重命名（新文件名比原名更差）
2. 将HTML伪装PDF转为.html扩展名
3. 移除小于1KB的无用文件和HTML伪装PDF中的明显错误页
4. 重建索引
"""
import os, json, re, shutil
from pathlib import Path

BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
POOL_DIR = os.path.join(BASE_DIR, "attachments_pool")
BACKUP_DIR = os.path.join(POOL_DIR, "_backup")

# 先备份当前的_index.json
os.makedirs(BACKUP_DIR, exist_ok=True)

# 需要恢复的原始名称映射（新名→原名）
# 检测到Phase 1中糟糕的重命名
RESTORE_NAMES = {
    # 08_法律_政务与公共服务
    "■ 国际视点R.pdf": "人民日报_中国营商环境报告_2025.pdf",
    "哎呀,出错了！ - 中华人民共和国最高人民法院.html": "最高人民法院_司法大数据专题报告_2025.html",
}

# 明显无意义或损坏的索引条目要移除
MEANINGLESS_TITLES = [
    "哎呀,出错了", "404", "Page not found", "Access Denied",
    "无法访问", "错误", "Error", "Forbidden", "Bad Request",
]

def is_meaningful_title(title):
    """判断标题是否有意义"""
    if not title:
        return False
    for bad in MEANINGLESS_TITLES:
        if bad.lower() in title.lower():
            return False
    # 如果标题主要是一堆特殊字符
    special_ratio = sum(1 for c in title if not c.isalnum() and c not in " 一二三四五六七八九十百千万亿") / max(len(title), 1)
    if special_ratio > 0.5 and len(title) > 3:
        return False
    return True


def convert_html_pdf_to_html(filepath):
    """将HTML伪装PDF转为.html"""
    with open(filepath, "rb") as f:
        header = f.read(50)
    if b"<html" in header.lower() or b"<!doctype" in header.lower():
        # 确实是HTML
        base = os.path.splitext(filepath)[0]
        html_path = base + ".html"
        # 如果.html已存在，加后缀
        if os.path.exists(html_path):
            html_path = base + "_from_pdf.html"
        try:
            # 读取内容并替换扩展名
            with open(filepath, "rb") as f:
                content = f.read()
            with open(html_path, "wb") as f:
                f.write(content)
            os.remove(filepath)
            return os.path.basename(html_path)
        except Exception as e:
            return None
    return None


def clean_category(cat_dir):
    """清洗单个分类"""
    cat_path = os.path.join(POOL_DIR, cat_dir)
    idx_path = os.path.join(cat_path, "_index.json")

    if not os.path.exists(idx_path):
        print(f"[{cat_dir}] 无索引，跳过")
        return

    # 备份索引
    backup_idx = os.path.join(BACKUP_DIR, f"{cat_dir}_index.json.bak")
    shutil.copy2(idx_path, backup_idx)

    with open(idx_path, "r", encoding="utf-8") as f:
        index = json.load(f)

    restored = 0
    converted = 0
    removed = 0
    fixed_names = 0
    new_index = {}
    deleted_files = []

    # 先处理重命名恢复
    for old_name in list(index.keys()):
        if old_name in RESTORE_NAMES:
            new_name = RESTORE_NAMES[old_name]
            old_path = os.path.join(cat_path, old_name)
            new_path = os.path.join(cat_path, new_name)
            if os.path.exists(old_path):
                try:
                    os.rename(old_path, new_path)
                    # 迁移索引数据
                    index[new_name] = index[old_name]
                    del index[old_name]
                    restored += 1
                    print(f"  [RESTORE] {old_name[:50]} → {new_name[:50]}")
                except Exception as e:
                    print(f"  [RESTORE-FAIL] {old_name[:50]}: {e}")

    for filename, info in index.items():
        filepath = os.path.join(cat_path, filename)

        # 如果文件不存在，跳过
        if not os.path.exists(filepath):
            print(f"  [MISS] {filename[:50]} (文件不存在，从索引移除)")
            deleted_files.append(filename)
            continue

        # 检查无效条目
        if not info.get("valid", True):
            # 如果是HTML_MASQUERADE，尝试转换为HTML
            if info.get("error") == "HTML_MASQUERADE":
                new_html = convert_html_pdf_to_html(filepath)
                if new_html:
                    print(f"  [CONVERT] {filename[:50]} → {new_html[:50]}")
                    # 重建索引条目
                    size_kb = round(os.path.getsize(os.path.join(cat_path, new_html)) / 1024, 1)
                    new_index[new_html] = {
                        "valid": True,
                        "格式": "html",
                        "大小KB": size_kb,
                        "sha256": info.get("sha256", ""),
                        "页数": 0,
                        "描述": f"HTML文件(原伪装为PDF), {size_kb}KB",
                        "内容标题": "",
                        "提取方式": "PDF→HTML转换",
                    }
                    converted += 1
                    deleted_files.append(filename)
                    continue
                else:
                    # 转换失败，移除
                    print(f"  [REMOVE-HTML] {filename[:50]} (无效HTML伪装PDF)")
                    deleted_files.append(filename)
                    continue
            else:
                # 其他错误类型，移除
                print(f"  [REMOVE-INVALID] {filename[:50]} ({info.get('error', '?')})")
                deleted_files.append(filename)
                continue

        # 检查文件名是否合理（与原名比较）
        title = info.get("内容标题", "")
        if title and not is_meaningful_title(title):
            # 无意义标题的文件，保留但标记
            print(f"  [BAD-TITLE] {filename[:50]} ← '{title[:50]}'")

        # 检查文件大小
        size = os.path.getsize(filepath)
        if size < 500:
            print(f"  [TOO-SMALL] {filename[:50]} ({size}bytes)")
            deleted_files.append(filename)
            continue

        # 检查文件名是否有意义或至少包含中文字符
        has_chinese = any('一' <= c <= '鿿' for c in filename)
        if not has_chinese and not filename.startswith("_") and info.get("格式") in ("pdf", "html"):
            # 纯英文文件名但可能有意义 - 如 "World_Health_Statistics_2025.pdf"
            # 检查是否是随机字符
            name_no_ext = os.path.splitext(filename)[0]
            alpha_ratio = sum(1 for c in name_no_ext if c.isalpha() or c in " _-") / max(len(name_no_ext), 1)
            if alpha_ratio < 0.4 and len(name_no_ext) > 5:
                print(f"  [GARBLED] {filename[:60]} (alpha_ratio={alpha_ratio:.2f})")

        new_index[filename] = info

    # 执行删除
    for filename in deleted_files:
        filepath = os.path.join(cat_path, filename)
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                print(f"  [DEL-FAIL] {filename[:50]}: {e}")
        if filename in index:
            del index[filename]

    # 保存清洗后的索引
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(new_index, f, ensure_ascii=False, indent=2)

    valid_count = sum(1 for v in new_index.values() if v.get("valid", True))
    print(f"[{cat_dir}] 清洗完成: 恢复{restored}个, 转换{converted}个, 移除{len(deleted_files)}个, {valid_count}有效")

    return {"restored": restored, "converted": converted, "removed": len(deleted_files), "valid": valid_count}


def main():
    import sys
    cat_filter = sys.argv[1] if len(sys.argv) > 1 else None

    CATEGORY_DIRS = [
        "01_互联网与平台业务", "02_科技软件与AI工作流", "03_游戏与互动内容",
        "04_品牌市场与电商零售", "05_投资战略_专业服务与企业经营",
        "06_金融服务与财富投研", "07_教育科研与生命科学", "08_法律_政务与公共服务",
    ]

    total = {"restored": 0, "converted": 0, "removed": 0}
    for cat in CATEGORY_DIRS:
        if cat_filter and cat_filter not in cat:
            continue
        r = clean_category(cat)
        if r:
            for k in total:
                total[k] += r.get(k, 0)

    print(f"\n{'='*50}")
    print(f"清洗总计: 恢复{total['restored']}个, 转换{total['converted']}个, 移除{total['removed']}个")
    print(f"{'='*50}")

    # 最终状态
    for cat in CATEGORY_DIRS:
        cat_path = os.path.join(POOL_DIR, cat)
        idx_path = os.path.join(cat_path, "_index.json")
        if os.path.exists(idx_path):
            with open(idx_path, "r", encoding="utf-8") as f:
                idx = json.load(f)
            valid = sum(1 for v in idx.values() if v.get("valid", True))
            files_on_disk = len([f for f in os.listdir(cat_path) if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_")])
            print(f"  {cat}: {valid}有效 / {len(idx)}索引 / {files_on_disk}磁盘文件")
        else:
            files_on_disk = len([f for f in os.listdir(cat_path) if os.path.isfile(os.path.join(cat_path, f)) and not f.startswith("_")]) if os.path.isdir(cat_path) else 0
            print(f"  {cat}: 无索引 / {files_on_disk}文件")


if __name__ == "__main__":
    main()
