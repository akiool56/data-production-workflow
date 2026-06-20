#!/usr/bin/env python3
"""Sample a few files to see their content titles"""
import os, sys
from pypdf import PdfReader

BASE = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"

samples = [
    ("01_互联网与平台业务", "中国数字经济发展研究报告_2025.pdf"),
    ("01_互联网与平台业务", "20170621110205702.pdf"),
    ("06_金融服务与财富投研", "9781513507750.pdf"),
    ("07_教育科研与生命科学", "2023年全国教育事业发展统计公报 - 中华人民共和国教育部政府门户网站.pdf"),
    ("02_科技软件与AI工作流", "2024埃森哲中国企业数字化转型指数.pdf"),
]

for cat, fname in samples:
    path = os.path.join(BASE, cat, fname)
    if not os.path.exists(path):
        print(f"[MISS] {cat}/{fname}")
        continue
    try:
        reader = PdfReader(path)
        meta_title = reader.metadata.get("/Title", "") if reader.metadata else ""

        text = ""
        for page in reader.pages[:1]:
            t = page.extract_text()
            if t:
                text = t[:500]

        print(f"\n=== {cat}/{fname} ===")
        print(f"Meta title: {meta_title[:120] if meta_title else '(none)'}")
        lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 5]
        print(f"First lines:")
        for l in lines[:5]:
            print(f"  {l[:120]}")
    except Exception as e:
        print(f"[ERR] {cat}/{fname}: {e}")
