#!/usr/bin/env python3
"""检查现有文件命名质量"""
import os, re

BASE = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"

for cat in sorted(os.listdir(BASE)):
    cat_path = os.path.join(BASE, cat)
    if not os.path.isdir(cat_path) or cat.startswith('_'):
        continue
    files = [f for f in os.listdir(cat_path) if os.path.isfile(os.path.join(cat_path, f))]
    # Skip index files
    files = [f for f in files if not f.startswith('_')]
    poor = [f for f in files if re.match(r'^\d+[_\.]', f) or 'www.' in f or 'FIT Document' in f or '!' in f or '\\' in f or len(f) > 100]
    # Also check files that are clearly URLs or random strings
    url_like = [f for f in files if re.match(r'^[a-f0-9]{32,}|^\d{10,}', f)]
    print(f"{cat}: {len(files)} files, {len(poor)} poor names, {len(url_like)} URL-like")
    if poor:
        for p in poor[:3]:
            fpath = os.path.join(cat_path, p)
            print(f"  ⚠ {p[:70]} ({os.path.getsize(fpath)//1024}KB)")
