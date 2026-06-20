"""
飞书 Open API 集成模块
- 上传附件到飞书存储
- 创建/更新多维表格记录
- 附件超链接生成
"""
import os
import time
import json
import hashlib
import requests


class FeishuClient:
    """飞书 API 客户端"""

    def __init__(self, app_id=None, app_secret=None, base_token=None, table_id=None):
        # 从环境变量或直接传入获取凭证
        self.app_id = app_id or os.environ.get("FEISHU_APP_ID", "")
        self.app_secret = app_secret or os.environ.get("FEISHU_APP_SECRET", "")
        self.base_token = base_token  # 多维表格的 app_token
        self.table_id = table_id
        self.access_token = None
        self.token_expires_at = 0

    # ========================================
    # 认证
    # ========================================
    def _get_token(self):
        """获取/刷新 tenant_access_token"""
        if self.access_token and time.time() < self.token_expires_at - 60:
            return self.access_token

        url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        resp = requests.post(url, json={
            "app_id": self.app_id,
            "app_secret": self.app_secret,
        }, timeout=30)
        data = resp.json()

        if data.get("code") != 0:
            raise Exception(f"飞书认证失败: {data.get('msg', data)}")

        self.access_token = data["tenant_access_token"]
        self.token_expires_at = time.time() + data.get("expire", 7200)
        print(f"  [KEY] 飞书认证成功")
        return self.access_token

    def _headers(self):
        return {
            "Authorization": f"Bearer {self._get_token()}",
            "Content-Type": "application/json",
        }

    # ========================================
    # 文件上传到飞书多维表格存储
    # ========================================
    def upload_file_to_bitable(self, file_path, file_name=None):
        """
        上传文件到多维表格存储，返回 file_token
        """
        token = self._get_token()
        file_name = file_name or os.path.basename(file_path)
        file_size = os.path.getsize(file_path)

        url = "https://open.feishu.cn/open-apis/drive/v1/medias/upload_all"

        with open(file_path, "rb") as f:
            file_content = f.read()

        # 构建 multipart/form-data
        files = {
            "file": (file_name, file_content),
        }
        data = {
            "file_name": file_name,
            "parent_type": "bitable_file",
            "parent_node": self.base_token,
            "size": str(file_size),
        }

        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            data=data,
            files=files,
            timeout=120,
        )
        result = resp.json()

        if result.get("code") != 0:
            raise Exception(f"文件上传失败: {result.get('msg', result)} (code={result.get('code')})")

        file_token = result["data"]["file_token"]
        print(f"    [OUT] 上传成功: {file_name} → {file_token[:20]}...")
        return file_token

    # ========================================
    # 多维表格记录操作
    # ========================================
    def create_record(self, fields):
        """
        创建一条记录
        fields: {"字段名": 值, ...}
        """
        url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.base_token}/tables/{self.table_id}/records"

        resp = requests.post(url, headers=self._headers(), json={"fields": fields}, timeout=30)
        result = resp.json()

        if result.get("code") != 0:
            raise Exception(f"创建记录失败: {result.get('msg', result)} (code={result.get('code')})")

        record_id = result["data"]["record"]["record_id"]
        return record_id

    def batch_create_records(self, records_fields, delay=0.6):
        """
        批量创建记录（每个记录包含 fields 字典）
        飞书限制：单次最多500条，但不支持并发写入同一张表
        采用逐条创建 + 延迟避免冲突
        """
        created = []
        for i, fields in enumerate(records_fields):
            try:
                record_id = self.create_record(fields)
                created.append(record_id)
                print(f"    [OK] [{i+1}/{len(records_fields)}] 写入成功: {record_id}")
            except Exception as e:
                print(f"    [FAIL] [{i+1}/{len(records_fields)}] 写入失败: {e}")
                created.append(None)

            # 避免并发写冲突
            if i < len(records_fields) - 1:
                time.sleep(delay)

        return created

    def update_record(self, record_id, fields):
        """更新一条记录"""
        url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.base_token}/tables/{self.table_id}/records/{record_id}"

        resp = requests.put(url, headers=self._headers(), json={"fields": fields}, timeout=30)
        result = resp.json()

        if result.get("code") != 0:
            raise Exception(f"更新记录失败: {result.get('msg', result)}")

        return result["data"]["record"]

    # ========================================
    # 获取表格字段映射
    # ========================================
    def get_table_fields(self):
        """获取表格所有字段，返回 {字段名: {type, id, ...}}"""
        url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.base_token}/tables/{self.table_id}/fields"

        resp = requests.get(url, headers=self._headers(), timeout=30)
        result = resp.json()

        if result.get("code") != 0:
            raise Exception(f"获取字段失败: {result.get('msg', result)}")

        fields = result["data"]["items"]
        return {f["field_name"]: f for f in fields}

    # ========================================
    # 便利方法：上传所有附件并构建记录
    # ========================================
    def upload_attachments(self, attachment_paths):
        """
        批量上传附件
        attachment_paths: [(file_path, display_name), ...]
        返回: [{"file_token": "xxx"}, ...] 列表
        """
        tokens = []
        for file_path, display_name in attachment_paths:
            if not os.path.exists(file_path):
                print(f"    [WARN] 文件不存在，跳过: {file_path}")
                continue
            try:
                ft = self.upload_file_to_bitable(file_path, display_name)
                tokens.append({"file_token": ft, "name": display_name})
            except Exception as e:
                print(f"    [FAIL] 上传失败 {display_name}: {e}")
                tokens.append(None)
        return tokens

    def build_question_record(self, question, attachment_tokens):
        """
        根据14个字段构建飞书记录
        附件列用 file_token 数组
        """
        # 构建附件数组（飞书附件字段格式）
        attachment_array = []
        for t in attachment_tokens:
            if t and "file_token" in t:
                attachment_array.append({"file_token": t["file_token"]})

        # 构建附件名列表（用于文本展示）
        attachment_names = []
        for t in attachment_tokens:
            if t and "name" in t:
                attachment_names.append(t["name"])

        # 多选字段需要数组格式
        fmt_tags = question.get("附件格式标签", "")
        if isinstance(fmt_tags, str):
            fmt_tags = [t.strip() for t in fmt_tags.replace(",", " ").replace("，", " ").split() if t.strip()]
        product_tags = question.get("产物格式标签", "")
        if isinstance(product_tags, str):
            product_tags = [t.strip() for t in product_tags.replace(",", " ").replace("，", " ").split() if t.strip()]

        # 文本字段清理（防TextFieldConvFail）
        def clean_text(val, max_len=40000):
            if not isinstance(val, str):
                return str(val) if val else ""
            # 移除控制字符（但保留中文和常用符号）
            cleaned = val.replace("\x00", "").replace("\r\n", "\n")
            if len(cleaned) > max_len:
                cleaned = cleaned[:max_len] + "\n...[已截断]"
            return cleaned

        record = {
            "uid": clean_text(question.get("uid", ""), 100),
            "题目": clean_text(question.get("题目", "")),
            "题目领域一级目录": clean_text(question.get("题目领域一级目录", ""), 100),
            "题目领域二级目录": clean_text(question.get("题目领域二级目录", ""), 100),
            "题目领域三级目录": clean_text(question.get("题目领域三级目录", ""), 200),
            "任务概括": clean_text(question.get("任务概括", ""), 500),
            "标注专家工作年限": clean_text(question.get("标注专家工作年限", ""), 50),
            "人类所需完成时间": clean_text(question.get("人类所需完成时间", ""), 50),
            "附件格式标签": fmt_tags,
            "附件内容（总结概括）": clean_text(question.get("附件内容（总结概括）", ""), 2000),
            "产物格式标签": product_tags,
            "产物内容（总结概括）": clean_text(question.get("产物内容（总结概括）", ""), 2000),
            "做题关键步骤（可选）": clean_text(question.get("做题关键步骤（可选）", ""), 2000),
        }

        # 如果有附件字段（类型17），用file_token数组
        if attachment_array:
            record["相关附件"] = attachment_array

        return record


def create_feishu_client_from_config():
    """
    从 config 创建飞书客户端（需要先设置环境变量或修改此处）
    """
    from config import FEISHU_APP_ID, FEISHU_APP_SECRET, FEISHU_BASE_TOKEN, FEISHU_TABLE_ID

    return FeishuClient(
        app_id=FEISHU_APP_ID,
        app_secret=FEISHU_APP_SECRET,
        base_token=FEISHU_BASE_TOKEN,
        table_id=FEISHU_TABLE_ID,
    )
