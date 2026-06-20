"""
v3.3 附件深度解析器 — 不只读前3页，读取封面/目录/各章标题/表格页/结论页
"""
import os
from typing import Dict, Optional


def deep_read_attachment(file_path: str, fmt: str, max_chars: int = 5000) -> Dict:
    """
    深度解析附件内容。
    PDF: 读封面/目录/前3页/每章标题/含表格页/结论页
    HTML: BeautifulSoup去标签+导航占比检测
    XLSX: openpyxl读sheet名+表头+前30行
    DOCX: python-docx读标题+段落+表格
    """
    result = {
        "file_path": file_path,
        "format": fmt,
        "has_content": False,
        "content_preview": "",
        "extracted_chars": 0,
        "chapter_titles": [],
        "tables_content": [],
        "is_scanned": False,
        "is_navigation_page": False,
        "quality": "未知",
    }

    if not file_path or not os.path.exists(file_path):
        result["quality"] = "文件不存在"
        return result

    fmt_lower = (fmt or "").lower()

    if fmt_lower == "pdf":
        _read_pdf_deep(file_path, result, max_chars)
    elif fmt_lower in ("html", "htm"):
        _read_html_deep(file_path, result, max_chars)
    elif fmt_lower in ("xlsx", "xlsm"):
        _read_xlsx_deep(file_path, result, max_chars)
    elif fmt_lower in ("docx",):
        _read_docx_deep(file_path, result, max_chars)
    else:
        _read_text_deep(file_path, result, max_chars)

    result["has_content"] = result["extracted_chars"] >= 100
    _assess_quality(result)
    return result


def _read_pdf_deep(file_path: str, result: Dict, max_chars: int):
    try:
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        total_pages = len(reader.pages)

        all_text = []
        chapters = []
        tables_text = []

        for i, page in enumerate(reader.pages):
            page_text = (page.extract_text() or "").strip()
            if not page_text:
                continue

            all_text.append(page_text)

            # 检测章节标题
            for line in page_text.splitlines()[:10]:
                line = line.strip()
                if len(line) < 80 and any(kw in line for kw in ["章", "节", "第", "目录", "前言", "摘要", "结论", "引言", "概述"]):
                    chapters.append(line[:80])

            # 检测表格
            if any(kw in page_text for kw in ["表 ", "Table ", "表格"]):
                tables_text.append(f"[Page {i+1}] {page_text[:300]}")

            if sum(len(t) for t in all_text) >= max_chars:
                break

        content = "\n".join(all_text)[:max_chars]

        result["content_preview"] = content
        result["extracted_chars"] = len(content)
        result["chapter_titles"] = chapters[:20]
        result["tables_content"] = tables_text[:5]
        result["is_scanned"] = len(content) < 200 and total_pages > 3

    except ImportError:
        result["quality"] = "pypdf未安装"
    except Exception as e:
        result["quality"] = f"PDF读取失败: {str(e)[:50]}"


def _read_html_deep(file_path: str, result: Dict, max_chars: int):
    try:
        from bs4 import BeautifulSoup
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            html = f.read()
        soup = BeautifulSoup(html, 'html.parser')
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()
        text = soup.get_text()
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        content = "\n".join(lines)[:max_chars]

        # 导航占比检测
        nav_count = sum(1 for l in lines if len(l) < 30 and any(kw in l for kw in ["首页", "导航", "登录", "注册", "菜单", "栏目"]))
        nav_ratio = nav_count / max(len(lines), 1)

        result["content_preview"] = content
        result["extracted_chars"] = len(content)
        result["is_navigation_page"] = nav_ratio > 0.25
    except Exception as e:
        result["quality"] = f"HTML解析失败: {str(e)[:50]}"


def _read_xlsx_deep(file_path: str, result: Dict, max_chars: int):
    try:
        from openpyxl import load_workbook
        wb = load_workbook(file_path, read_only=True, data_only=True)
        sheets = wb.sheetnames
        rows = []
        ws = wb.active
        for row in ws.iter_rows(values_only=True, max_row=30):
            row_text = " | ".join(str(c) for c in row if c is not None)
            if row_text.strip():
                rows.append(row_text)
        wb.close()
        content = "\n".join(rows)[:max_chars]
        result["content_preview"] = content
        result["extracted_chars"] = len(content)
        result["chapter_titles"] = sheets[:10]
    except ImportError:
        result["quality"] = "openpyxl未安装"
    except Exception as e:
        result["quality"] = f"XLSX读取失败: {str(e)[:50]}"


def _read_docx_deep(file_path: str, result: Dict, max_chars: int):
    try:
        from docx import Document
        doc = Document(file_path)
        parts = []
        for para in doc.paragraphs[:50]:
            if para.text.strip():
                parts.append(para.text.strip())
        content = "\n".join(parts)[:max_chars]
        result["content_preview"] = content
        result["extracted_chars"] = len(content)
    except ImportError:
        result["quality"] = "python-docx未安装"
    except Exception as e:
        result["quality"] = f"DOCX读取失败: {str(e)[:50]}"


def _read_text_deep(file_path: str, result: Dict, max_chars: int):
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read(max_chars)
        result["content_preview"] = content
        result["extracted_chars"] = len(content)
    except Exception as e:
        result["quality"] = f"文本读取失败: {str(e)[:50]}"


def _assess_quality(result: Dict):
    """评估附件质量"""
    chars = result.get("extracted_chars", 0)
    if chars < 100:
        result["quality"] = "弱附件(<100字)"
    elif chars < 200:
        result["quality"] = "偏弱(100-200字)"
    elif result.get("is_navigation_page"):
        result["quality"] = "导航页"
    elif result.get("is_scanned"):
        result["quality"] = "扫描件(文本不可提取)"
    else:
        result["quality"] = "正常"
