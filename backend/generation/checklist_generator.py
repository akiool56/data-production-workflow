"""
v3.3 打分checklist生成器 — 基于题目内容和步骤生成7-9条checklist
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


def generate_checklist(
    topic_text: str,
    task_summary: str,
    steps: List[str],
    has_attachments: bool = False,
    llm_client=None,
) -> List[str]:
    """
    生成7-9条打分checklist，全部以"是否"开头。
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    cl_config = load_yaml_config(os.path.join(BASE, "config", "checklist_rules.yaml"))
    rules = cl_config.get("checklist_rules", {})

    min_cl = rules.get("min_count", 7)
    max_cl = rules.get("max_count", 9)
    required_dims = rules.get("required_dimensions", [])

    if llm_client:
        steps_text = "\n".join(steps[:8])
        att_hint = "有附件：题目中包含附件，checklist中必须有'是否引用了附件中的关键信息'" if has_attachments else ""

        prompt = f"""为以下题目生成{min_cl}-{max_cl}条打分checklist。

题目：{topic_text[:300]}
步骤：{steps_text}
{att_hint}

要求：
- 全部以"是否"开头
- 包含以下维度：{', '.join(required_dims[:5])}
- 每条可验证，不是流程空话
- 必须包含防编造/防幻觉条款
- 不要只写"是否结构完整"

直接输出checklist，每行一条："""

        try:
            result = llm_client.chat("你是出题专家。", prompt, temperature=0.5, max_tokens=500, json_mode=False)
            text = str(result).strip() if result else ""
            if text:
                items = [line.strip() for line in text.splitlines() if line.strip() and "是否" in line[:5]]
                if min_cl <= len(items) <= max_cl:
                    return items
        except Exception:
            pass

    # Fallback
    items = [
        "是否覆盖了题目中的核心任务",
        "是否使用了题目中给定的关键数据和约束条件",
    ]
    if has_attachments:
        items.append("是否正确引用了附件中的关键信息，且有来源标注")
    items.extend([
        "是否完成了关键比较、归因或风险判断",
        "是否区分了事实、合理推断和不确定信息",
        "是否给出了明确的结论或判断",
        "是否避免编造不存在的数据、链接、法规、附件或企业信息",
        "是否保持产物格式与题目要求一致",
        "是否分析逻辑连贯且结论有依据支撑",
    ])
    return items[:max_cl]
