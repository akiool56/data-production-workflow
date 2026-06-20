"""
v3.3 L2 checklist生成器 — 7-10条"是否"打分checklist，含产物验收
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


def generate_l2_checklist(
    topic_text: str,
    skeleton: Dict,
    steps: List[str],
    has_attachments: bool = False,
    llm_client=None,
) -> List[str]:
    """生成7-10条L2打分checklist"""
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    cl_config = load_yaml_config(os.path.join(BASE, "config", "l2_checklist_rules.yaml"))
    rules = cl_config.get("l2_checklist_rules", {})

    min_cl = rules.get("min_count", 7)
    max_cl = rules.get("max_count", 10)
    required_dims = rules.get("required_dimensions", [])

    output_format = skeleton.get("output_format", "DOCX/Word")
    attachment_names = skeleton.get("attachments_needed", [])

    if llm_client:
        steps_text = "\n".join(steps[:12])
        att_hint = ""
        if has_attachments and attachment_names:
            att_hint = f"附件（共{len(attachment_names)}份）：必须有'是否跨附件核验关键事实'和'是否识别附件冲突或缺口'"

        prompt = f"""为以下L2流程型题目生成{min_cl}-{max_cl}条打分checklist。

题目：{topic_text[:400]}
步骤：{steps_text}
产物格式：{output_format}
{att_hint}

必须覆盖的维度：
{chr(10).join(f'- {d}' for d in required_dims[:8])}

要求：
- 全部以"是否"开头
- 每条有明确的答案预期（可验证）
- 必须涉及附件使用
- 必须涉及产物验收（可编辑、可打开、格式正确）
- 最后一条必须是防编造条款（如"是否避免编造附件中不存在的数据、企业名称、政策条款或统计数字"）
- 禁止写"是否符合L2流程型"等与题目无关的描述
- 如果产物是XLSX，需检查公式/来源表/假设表
- 如果产物是HTML，需检查可打开/交互状态/移动端

直接输出checklist，每行一条，格式如\"1. 是否...\"："""

        try:
            result = llm_client.chat("你是出题专家。", prompt, temperature=0.5, max_tokens=600, json_mode=False)
            text = str(result).strip() if result else ""
            if text:
                items = []
                for line in text.splitlines():
                    line = line.strip()
                    if not line or len(line) < 10:
                        continue
                    # 宽松匹配："是否"在行首或编号后（"1. 是否" / "1、是否" / "是否"）
                    has_shifou = "是否" in line[:10]
                    if not has_shifou:
                        continue
                    # ★ 保留编号前缀（如"1. 是否"），不再去掉，确保checklist有清晰分点
                    cleaned = line.lstrip("- *").strip()
                    if "是否" in cleaned[:5] and len(cleaned) > 8:
                        items.append(cleaned)
                # 确保有防编造/防幻觉条款
                has_anti_fake = any("编造" in c or "幻觉" in c or "虚构" in c or "凭空" in c for c in items)
                if not has_anti_fake:
                    anti_fake = "是否避免编造附件中不存在的数据、企业名称、政策条款或统计数字"
                    # 保持编号风格：检测最后一条是否有编号前缀
                    if items and items[-1].startswith(("1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.", "10.")):
                        next_num = len(items) + 1
                        anti_fake = f"{next_num}. 是否{anti_fake[2:]}"
                    items.append(anti_fake)
                    print(f"    [L2-CL] 补充防编造条款（第{len(items)}条）")

                # 宽松接受: 6-12条
                if 6 <= len(items) <= 12:
                    return items[:max_cl]
                elif len(items) >= 5:
                    print(f"    [L2-CL] LLM生成{len(items)}条，补到{min_cl}条")
        except Exception as e:
            raise RuntimeError(f"L2 checklist生成LLM调用失败: {e}")

    raise RuntimeError("L2 checklist生成需要LLM客户端，但未提供")
