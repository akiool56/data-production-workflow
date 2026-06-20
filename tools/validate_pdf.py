#!/usr/bin/env python3
"""
PDF附件下载校验脚本
输入: URL列表CSV（至少含 url 列）
输出: manifests/pdf_candidates.csv（含完整校验结果）

用法: python tools/validate_pdf.py <input_csv> [--out-dir downloads/raw] [--manifest manifests/pdf_candidates.csv]
"""

import os
import sys
import csv
import json
import hashlib
import time
import argparse
from pathlib import Path
from urllib.parse import urlparse, unquote

import requests
from requests.exceptions import RequestException

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# 媒体类域名黑名单（不下载）
MEDIA_DOMAINS = [
    "mp.weixin.qq.com", "zhihu.com", "weibo.com", "bilibili.com",
    "news.qq.com", "news.163.com", "news.sina.com.cn", "news.sohu.com",
    "thepaper.cn", "36kr.com", "huxiu.com", "jiemian.com",
    "toutiao.com", "xueqiu.com", "cls.cn", "ifeng.com",
    "sohu.com", "sina.com.cn", "qq.com", "163.com",
]

GEO_BLOCKED_DOMAINS = [
    "google.com", "pdf.marketpublishers.com", "slideshare.net",
    "scribd.com", "coursehero.com", "chegg.com", "bloomberg.com",
    "ft.com", "wsj.com", "nytimes.com",
]


def extract_domain(url):
    try:
        return urlparse(url).netloc.lower()
    except:
        return ""


def guess_filename(url, content_type=""):
    """从URL或Content-Type推测文件名"""
    path = unquote(urlparse(url).path)
    basename = os.path.basename(path)
    if basename and "." in basename:
        name = basename.split("?")[0].split("#")[0]
        if len(name) <= 200:
            return name
    # 从URL末尾提取
    parts = path.rstrip("/").split("/")
    for p in reversed(parts):
        if p and len(p) <= 100:
            if "." in p:
                return p.split("?")[0]
            return f"{p}.pdf"
    return f"download_{int(time.time())}.pdf"


def head_check(url, timeout=15):
    """HEAD 请求预检"""
    try:
        r = requests.head(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        return {
            "status_code": r.status_code,
            "content_type": r.headers.get("Content-Type", ""),
            "content_length": r.headers.get("Content-Length", ""),
            "final_url": r.url,
        }
    except RequestException as e:
        return {"status_code": 0, "content_type": "", "content_length": "", "final_url": url, "error": str(e)}


def validate_pdf_file(filepath):
    """校验PDF文件：文件头、大小、页数、文本"""
    result = {
        "is_pdf": False,
        "size_kb": 0,
        "page_count": 0,
        "text_preview": "",
        "sha256": "",
        "fail_reason": "",
    }

    if not os.path.exists(filepath):
        result["fail_reason"] = "文件不存在"
        return result

    size = os.path.getsize(filepath)
    result["size_kb"] = round(size / 1024, 1)

    if size < 1024:
        result["fail_reason"] = f"文件过小 ({result['size_kb']}KB)"
        return result

    # 计算SHA256
    try:
        with open(filepath, "rb") as f:
            result["sha256"] = hashlib.sha256(f.read()).hexdigest()
    except:
        result["fail_reason"] = "无法计算SHA256"
        return result

    # 检查文件头 %PDF
    try:
        with open(filepath, "rb") as f:
            header = f.read(10)
        if not header.startswith(b"%PDF"):
            # 检查是否是HTML伪装
            html_check = header[:15].lower()
            if b"<!doctype" in html_check or b"<html" in html_check:
                result["fail_reason"] = "HTML页面伪装成PDF"
            else:
                result["fail_reason"] = f"非PDF文件头: {header[:20]!r}"
            return result
    except Exception as e:
        result["fail_reason"] = f"读取文件头失败: {e}"
        return result

    result["is_pdf"] = True

    # 用pypdf读取页数和文本
    try:
        from pypdf import PdfReader
        reader = PdfReader(filepath)
        result["page_count"] = len(reader.pages)
        text_parts = []
        for i, page in enumerate(reader.pages):
            if i >= 3:
                break
            t = page.extract_text()
            if t:
                text_parts.append(t)
        preview = " ".join(text_parts)[:1000].replace("\n", " ").replace("\r", " ")
        result["text_preview"] = preview
    except ImportError:
        result["fail_reason"] = "pypdf未安装"
    except Exception as e:
        result["fail_reason"] = f"PDF解析失败: {str(e)[:100]}"

    return result


def download_file(url, save_path, timeout=60):
    """下载文件"""
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True, stream=True)
        if r.status_code != 200:
            return False, f"HTTP {r.status_code}"
        ct = r.headers.get("Content-Type", "").lower()
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
        actual_size = os.path.getsize(save_path)
        if actual_size < 1024:
            os.remove(save_path)
            return False, f"下载文件过小 ({actual_size} bytes)"
        return True, f"OK ({actual_size} bytes, ct={ct[:60]})"
    except RequestException as e:
        return False, f"下载失败: {str(e)[:100]}"


def should_skip_domain(url):
    """检查是否应跳过该域名"""
    domain = extract_domain(url)
    for blocked in MEDIA_DOMAINS + GEO_BLOCKED_DOMAINS:
        if blocked in domain:
            return True, blocked
    return False, ""


def process_urls(input_csv, out_dir="downloads/raw", manifest_path="manifests/pdf_candidates.csv"):
    """主流程：处理URL列表"""
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)

    # 读取URL列表
    urls = []
    with open(input_csv, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            url = row.get("url", "").strip()
            if url and url.startswith("http"):
                urls.append({
                    "url": url,
                    "title_hint": row.get("title", row.get("title_guess", "")),
                    "source_hint": row.get("source", row.get("机构", "")),
                })

    if not urls:
        print("[ERROR] 未找到有效URL")
        return

    print(f"[INFO] 共 {len(urls)} 个URL待处理")
    results = []
    seen_sha256 = set()

    for i, item in enumerate(urls):
        url = item["url"]
        print(f"\n[{i+1}/{len(urls)}] {url[:100]}")

        title_guess = item.get("title_hint", "") or guess_filename(url)
        source_guess = item.get("source_hint", "") or extract_domain(url)

        # 域名过滤
        skip, reason = should_skip_domain(url)
        if skip:
            print(f"  [SKIP] 域名被屏蔽: {reason}")
            results.append({
                "title_guess": title_guess, "url": url,
                "status_code": 0, "content_type": "", "size_kb": 0,
                "sha256": "", "is_pdf": False, "page_count": 0,
                "text_preview": "", "fail_reason": f"域名屏蔽: {reason}",
            })
            continue

        # HEAD预检
        head = head_check(url)
        if head.get("error"):
            print(f"  [SKIP] HEAD失败: {head['error'][:60]}")
            results.append({
                "title_guess": title_guess, "url": url,
                "status_code": head["status_code"], "content_type": head.get("content_type", ""),
                "size_kb": 0, "sha256": "", "is_pdf": False, "page_count": 0,
                "text_preview": "", "fail_reason": f"HEAD: {head['error'][:80]}",
            })
            continue

        if head["status_code"] != 200:
            print(f"  [SKIP] HTTP {head['status_code']}")
            results.append({
                "title_guess": title_guess, "url": url,
                "status_code": head["status_code"], "content_type": head.get("content_type", ""),
                "size_kb": 0, "sha256": "", "is_pdf": False, "page_count": 0,
                "text_preview": "", "fail_reason": f"HTTP {head['status_code']}",
            })
            continue

        # 下载
        filename = guess_filename(head.get("final_url", url), head.get("content_type", ""))
        save_path = os.path.join(out_dir, filename)
        if os.path.exists(save_path):
            save_path = os.path.join(out_dir, f"{i}_{filename}")

        print(f"  [DL] -> {filename[:60]}")
        success, msg = download_file(head["final_url"], save_path)
        if not success:
            print(f"  [FAIL] {msg[:80]}")
            results.append({
                "title_guess": title_guess, "url": url,
                "status_code": head["status_code"], "content_type": head.get("content_type", ""),
                "size_kb": 0, "sha256": "", "is_pdf": False, "page_count": 0,
                "text_preview": "", "fail_reason": msg[:150],
            })
            continue

        # PDF校验
        validation = validate_pdf_file(save_path)
        print(f"  [CHECK] PDF={validation['is_pdf']} pages={validation['page_count']} "
              f"size={validation['size_kb']}KB {'OK' if validation['is_pdf'] and not validation['fail_reason'] else validation.get('fail_reason','?')}")

        # SHA256去重
        sha = validation.get("sha256", "")
        if sha and sha in seen_sha256:
            print(f"  [DUP] SHA256重复，删除")
            os.remove(save_path)
            validation["fail_reason"] = (validation.get("fail_reason", "") + " SHA256重复").strip()

        if sha:
            seen_sha256.add(sha)

        # 删除无效文件
        if not validation["is_pdf"] or validation.get("fail_reason"):
            try:
                os.remove(save_path)
            except:
                pass

        results.append({
            "title_guess": title_guess,
            "url": url,
            "status_code": head["status_code"],
            "content_type": head.get("content_type", ""),
            "size_kb": validation["size_kb"],
            "sha256": sha,
            "is_pdf": validation["is_pdf"],
            "page_count": validation["page_count"],
            "text_preview": validation["text_preview"][:500],
            "fail_reason": validation.get("fail_reason", ""),
        })

        time.sleep(1)  # 礼貌等待

    # 输出manifest
    fieldnames = ["title_guess", "url", "status_code", "content_type", "size_kb",
                  "sha256", "is_pdf", "page_count", "text_preview", "fail_reason"]
    with open(manifest_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)

    # 统计
    total = len(results)
    valid = sum(1 for r in results if r["is_pdf"] and not r["fail_reason"])
    print(f"\n{'='*60}")
    print(f"[DONE] 总数: {total} | 有效PDF: {valid} | 失败: {total - valid}")
    print(f"[OUTPUT] {manifest_path}")
    print(f"[FILES] {out_dir}/")


def main():
    parser = argparse.ArgumentParser(description="PDF附件下载校验工具")
    parser.add_argument("input_csv", help="输入CSV（含url列）")
    parser.add_argument("--out-dir", default="downloads/raw", help="下载目录")
    parser.add_argument("--manifest", default="manifests/pdf_candidates.csv", help="输出manifest路径")
    args = parser.parse_args()

    if not os.path.exists(args.input_csv):
        print(f"[ERROR] 输入文件不存在: {args.input_csv}")
        sys.exit(1)

    process_urls(args.input_csv, args.out_dir, args.manifest)


if __name__ == "__main__":
    main()
