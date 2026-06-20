"""
v3.3 做题关键步骤生成器 — 基于题目内容和附件信息生成5-8步
"""
import os
from typing import Dict, List


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def generate_steps(
    topic_text: str,
    task_summary: str,
    has_attachments: bool = False,
    attachment_names: List[str] = None,
    llm_client=None,
) -> List[str]:
    """
    生成5-8条做题关键步骤。
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    step_config = load_yaml_config(os.path.join(BASE, "config", "step_rules.yaml"))
    rules = step_config.get("step_rules", {})

    min_steps = rules.get("min_count", 5)
    max_steps = rules.get("max_count", 8)
    required_flow = rules.get("required_flow", [])

    if attachment_names is None:
        attachment_names = []

    if llm_client:
        att_hint = ""
        if has_attachments and attachment_names:
            att_hint = f"\n附件：{', '.join(attachment_names[:3])}\n有附件时必须包含'从附件提取有效信息'和'用公开资料交叉核验'两步。"

        prompt = f"""为以下题目生成{min_steps}-{max_steps}条做题关键步骤。

题目：{topic_text[:300]}
任务概括：{task_summary}
{att_hint}

要求：
- 每条一个编号（1. 2. 3. ...）
- 一条一句话，说清楚做什么
- 逻辑顺序：{', '.join(required_flow)}
- 不要写'首先''其次''最后'
- 不要空泛的'进行自检''整理输出'

直接输出步骤，每行一条："""

        try:
            result = llm_client.chat("你是出题专家。", prompt, temperature=0.5, max_tokens=500, json_mode=False)
            text = str(result).strip() if result else ""
            if text:
                steps = [line.strip() for line in text.splitlines() if line.strip() and (line[0].isdigit() or line.startswith("- "))]
                steps = [s.lstrip("0123456789.-)） ") for s in steps]
                if min_steps <= len(steps) <= max_steps:
                    return steps
        except Exception:
            pass

    # Fallback
    steps = [
        "明确任务对象和约束条件",
        "提取题目中的关键数据和信息" if not has_attachments else "从附件提取关键数据和信息",
        "收集必要的公开资料或竞品信息",
        "核验关键事实和数据口径",
        "建立分析框架进行比较/归因/风险判断",
        "形成初步结论并评估不确定性",
        "输出最终结果，标注限制条件和信息来源",
    ]
    return steps[:max_steps]
