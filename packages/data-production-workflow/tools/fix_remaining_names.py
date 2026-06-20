#!/usr/bin/env python3
"""
修复剩余命名问题：对有内容但无意义文件名的文件做进一步处理
"""
import os, re, json
from pypdf import PdfReader

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"

def extract_first_real_line(filepath):
    """尝试从PDF提取第一行有意义文本作为标题"""
    try:
        reader = PdfReader(filepath)
        for page in reader.pages[:5]:
            text = page.extract_text()
            if not text:
                continue
            lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 10]
            for l in lines:
                # 过滤掉明显的乱码/无意义行
                if sum(1 for c in l if ord(c) > 127) > len(l) * 0.3:
                    continue
                if re.match(r'^[\d\W\s]{10,}$', l):
                    continue
                meaningful = l[:80].strip()
                # 去掉常见的非标题前缀
                for prefix in ['1 ', '2 ', '3 ', '第', '目', '录', '前', '言', '摘', '要']:
                    if meaningful.startswith(prefix) and len(meaningful) > 5:
                        return meaningful
                if len(meaningful) > 10:
                    return meaningful
        return ""
    except:
        return ""

def safe_name(title, ext):
    if not title:
        return None
    name = title.strip().replace("/", "_").replace("\\", "_")
    name = re.sub(r'[\\/:*?"<>|\n\r\t]+', "_", name)
    name = re.sub(r'[_\s]{2,}', "_", name)
    name = name.strip("._- ")
    name = name[:100]
    if not name.lower().endswith(ext.lower()):
        name += ext
    return name

# Files to fix: (category, old_name_pattern, new_name_override_or_method)
files_to_fix = [
    # 03 - garbled HTML - extract original title from content
    ("03_游戏与互动内容", lambda f: "Ϸ" in f or "��" in f),
    # 06 - garbled PDF
    ("06_金融服务与财富投研", lambda f: f.startswith("68379")),
    # 08 - numbered PDF
    ("08_法律_政务与公共服务", lambda f: f.startswith("16 GR2023")),
]

fixed_count = 0

for cat_dir, matcher in files_to_fix:
    cat_path = os.path.join(POOL_DIR, cat_dir)
    idx_path = os.path.join(cat_path, "_index.json")

    if not os.path.exists(idx_path):
        continue

    with open(idx_path, "r", encoding="utf-8") as f:
        index = json.load(f)

    for old_name in list(index.keys()):
        if not matcher(old_name):
            continue

        filepath = os.path.join(cat_path, old_name)
        if not os.path.exists(filepath):
            continue

        ext = os.path.splitext(old_name)[1]
        print(f"[{cat_dir}] 处理: {old_name[:60]}...", end=" ")

        # Try to extract a real title
        if ext.lower() == ".pdf":
            title = extract_first_real_line(filepath)
        elif ext.lower() in (".html", ".htm"):
            from bs4 import BeautifulSoup
            try:
                with open(filepath, "r", encoding="utf-8", errors="replace") as fh:
                    soup = BeautifulSoup(fh.read(), "html.parser")
                title_tag = soup.find("title")
                title = title_tag.get_text(strip=True)[:100] if title_tag else ""
                h1 = soup.find("h1")
                if not title and h1:
                    title = h1.get_text(strip=True)[:100]
            except:
                title = ""
        else:
            title = ""

        if title and len(title) > 5:
            new_name = safe_name(title, ext)
            if new_name:
                # Check if new name already exists
                new_path = os.path.join(cat_path, new_name)
                if os.path.exists(new_path):
                    base, ex = os.path.splitext(new_name)
                    new_name = f"{base}_v2{ex}"
                    new_path = os.path.join(cat_path, new_name)

                try:
                    os.rename(filepath, new_path)
                    # Update index
                    index[new_name] = index.pop(old_name)
                    print(f"→ {new_name[:60]}")
                    fixed_count += 1
                except Exception as e:
                    print(f"RENAME-ERR: {e}")
            else:
                print("跳过(无合法文件名)")
        else:
            print(f"跳过(无法提取标题)")

    # Save updated index
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

print(f"\n修复完成: {fixed_count}个文件重命名")
