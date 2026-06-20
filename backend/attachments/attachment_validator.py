"""
v3.3 附件严格验证器 — HEAD预检→下载→格式校验→真实文件头检测
"""
import os
import requests
from typing import Tuple, Optional


def validate_attachment_url(url: str, timeout: int = 10) -> Tuple[bool, str, Optional[dict]]:
    """
    HEAD预检验证URL可达性和文件类型。
    返回 (is_valid, reason, metadata)
    """
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    meta = {"url": url, "status_code": 0, "content_type": "", "content_length": 0, "filename": ""}

    try:
        # HEAD预检
        resp = requests.head(url, headers=headers, timeout=timeout, allow_redirects=True)
        meta["status_code"] = resp.status_code

        if resp.status_code >= 400:
            return False, f"HTTP {resp.status_code} (HEAD不可达)", meta

        meta["content_type"] = resp.headers.get("Content-Type", "")
        meta["content_length"] = int(resp.headers.get("Content-Length", 0))

        # Content-Disposition → 真实文件名
        cd = resp.headers.get("Content-Disposition", "")
        if cd:
            import re
            from urllib.parse import unquote
            match = re.findall(r'filename\*?=(?:UTF-8\'\')?"?([^";\s]+)', cd)
            if match:
                meta["filename"] = unquote(match[0])

        return True, "HEAD可达", meta

    except requests.Timeout:
        return False, "HEAD超时", meta
    except Exception as e:
        return False, f"HEAD异常: {str(e)[:80]}", meta


def download_and_validate(
    url: str,
    save_dir: str,
    expected_format: str = "pdf",
    timeout: int = 30,
) -> Tuple[bool, str, Optional[str]]:
    """
    下载并严格验证文件。
    返回 (success, reason, file_path)
    """
    os.makedirs(save_dir, exist_ok=True)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "*/*",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True)

        if resp.status_code != 200:
            return False, f"HTTP {resp.status_code}", None

        content = resp.content
        content_length = len(content)

        # 大小检查
        if content_length < 500:
            return False, f"文件过小({content_length}bytes, 可能是错误页面)", None
        if content_length < 1000:
            return False, f"文件疑似不完整({content_length}bytes)", None

        # 临时保存
        import tempfile
        tmp_path = os.path.join(save_dir, f"_tmp_{abs(hash(url))}.{expected_format}")
        with open(tmp_path, 'wb') as f:
            f.write(content)

        # 真实文件头校验
        is_valid, reason = _validate_file_header(tmp_path, expected_format)
        if not is_valid:
            os.remove(tmp_path)
            return False, reason, None

        return True, f"下载成功({content_length}bytes)", tmp_path

    except requests.Timeout:
        return False, "下载超时", None
    except Exception as e:
        return False, f"下载异常: {str(e)[:80]}", None


def _validate_file_header(file_path: str, expected_format: str) -> Tuple[bool, str]:
    """真实文件头检测"""
    if not os.path.exists(file_path):
        return False, "文件不存在"

    with open(file_path, 'rb') as f:
        header = f.read(20)

    fmt = expected_format.lower() if expected_format else ""

    if fmt == "pdf":
        if header[:5] == b'%PDF-':
            return True, "真实PDF"
        if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
            return False, "HTML页面伪装成PDF"
        return False, f"非PDF格式，文件头: {header[:20]}"

    if fmt in ("xlsx", "xlsm", "docx", "pptx"):
        if header[:2] == b'PK':
            return True, f"真实{fmt.upper()}(ZIP)"
        if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
            return False, f"HTML页面伪装成{fmt.upper()}"
        return False, f"非{fmt.upper()}，文件头: {header[:20]}"

    if fmt == "csv":
        if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
            return False, "HTML页面伪装成CSV"
        return True, "文本文件"

    if fmt == "html":
        return True, "HTML文件"

    if b'<!DOCTYPE' in header[:10] or b'<html' in header[:10].lower():
        return False, f"HTML伪装成{fmt or '未知格式'}"

    return True, f"格式未深度校验"
