"""
DeepSeek API 客户端封装
"""
import json
import time
import re
import requests
from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL


def sanitize_text(text):
    """清洗文本：移除emoji和Windows GBK控制台无法编码的字符"""
    if isinstance(text, str):
        # 移除所有非BMP字符（emoji等4字节Unicode，如U+1F4E6）
        text = ''.join(c for c in text if ord(c) <= 0xFFFF)
        # GBK兜底：用replace模式确保可编码
        text = text.encode('gbk', errors='replace').decode('gbk')
    elif isinstance(text, dict):
        return {sanitize_text(k): sanitize_text(v) for k, v in text.items()}
    elif isinstance(text, list):
        return [sanitize_text(item) for item in text]
    return text


class DeepSeekClient:
    """DeepSeek API 调用封装，带重试和错误处理"""

    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or DEEPSEEK_API_KEY
        self.base_url = DEEPSEEK_BASE_URL
        self.model = model or DEEPSEEK_MODEL
        self.max_retries = 3
        self.retry_delay = 2

    def _call_api(self, messages, temperature=0.8, max_tokens=8192, response_format=None):
        """核心API调用"""
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        for attempt in range(self.max_retries):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=120)
                if resp.status_code == 200:
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
                elif resp.status_code == 429:
                    wait = self.retry_delay * (2 ** attempt)
                    print(f"  [WARN] 速率限制，等待 {wait}s...")
                    time.sleep(wait)
                else:
                    print(f"  [WARN] HTTP {resp.status_code}: {resp.text[:200]}")
                    if attempt < self.max_retries - 1:
                        time.sleep(self.retry_delay)
            except requests.Timeout:
                print(f"  [WARN] 请求超时，重试 {attempt+1}/{self.max_retries}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay * 2)
            except Exception as e:
                print(f"  [WARN] 请求异常: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)

        raise Exception(f"API调用失败，已重试{self.max_retries}次")

    def chat(self, system_prompt, user_prompt, temperature=0.8, max_tokens=8192, json_mode=False):
        """通用对话接口"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        kwargs = {"temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = self._call_api(messages, **kwargs)

        if json_mode:
            try:
                result = json.loads(response)
                return sanitize_text(result)
            except json.JSONDecodeError:
                # 尝试提取JSON块
                match = re.search(r'\{.*\}', response, re.DOTALL)
                if match:
                    result = json.loads(match.group())
                    return sanitize_text(result)
                raise ValueError(f"无法解析JSON: {response[:500]}")
        return sanitize_text(response)

    def chat_with_messages(self, messages, temperature=0.8, max_tokens=8192):
        """多轮对话接口"""
        return self._call_api(messages, temperature=temperature, max_tokens=max_tokens)


# 全局单例
client = DeepSeekClient()
