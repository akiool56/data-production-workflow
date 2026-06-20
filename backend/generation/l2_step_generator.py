"""
v3.4 L2步骤生成器 — 5-9条流程型做题步骤，每个附件独立成步，句式变换
"""
import os
import random
from typing import Dict, List


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


# 描述附件的句式和动词池，避免每个步骤都是"阅读附件N，提取..."
ATTACHMENT_VERB_PATTERNS = [
    "先阅读附件{N}，提取{what}，判断{judge}",
    "阅读附件{N}，围绕{what}提取{detail}",
    "打开附件{N}，按{what}梳理{detail}",
    "从附件{N}中提取{what}，与{detail}对照",
    "基于附件{N}的{what}，核算{detail}",
    "引用附件{N}中的{what}，评估{detail}",
    "根据附件{N}列明的{what}，核对{detail}",
    "查阅附件{N}，将{what}与{detail}进行交叉验证",
    "以附件{N}为基准，统一{what}口径并测算{detail}",
    "提取附件{N}中关于{what}的数据，建立{detail}",
]

SYNTHESIS_PATTERNS = [
    "将附件{start}至附件{end}的信息汇总成{what}",
    "综合附件{start}至附件{end}的分析结果，形成{what}",
    "基于附件{start}至附件{end}的全部信息，输出{what}",
]

SELF_CHECK_PATTERNS = [
    "最后做一致性自检：{what}之间不得互相矛盾；不得新增附件未要求的证明或虚构{detail}",
    "完成产物后进行全面核验：{what}是否逻辑自洽，{detail}是否与附件原文一致",
    "对产物进行最终校验：确认{what}均可追溯到附件原文，{detail}无编造",
]


def generate_l2_steps(
    topic_text: str,
    skeleton: Dict,
    has_attachments: bool = False,
    llm_client=None,
) -> List[str]:
    """生成5-9条L2做题关键步骤，每个附件独立成步，句式变换"""
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    step_config = load_yaml_config(os.path.join(BASE, "config", "l2_step_rules.yaml"))
    rules = step_config.get("l2_step_rules", {})

    min_steps = rules.get("min_count", 8)
    max_steps = rules.get("max_count", 15)
    required_flow = rules.get("required_flow", [])

    main_workflow = skeleton.get("main_workflow", "")
    output_format = skeleton.get("output_format", "DOCX/Word")
    attachment_names = skeleton.get("attachments_needed", [])
    attachment_roles = skeleton.get("attachment_roles", {})

    if llm_client:
        att_steps_hint = ""
        if has_attachments and attachment_names:
            att_list = []
            for idx, name in enumerate(attachment_names):
                role = attachment_roles.get(name, "分析")
                att_list.append(f"附件{idx+1}：《{name}》（用途：{role}）")
            att_steps_hint = "\n".join(att_list)
            att_steps_hint += f"\n\n要求：每个附件独立成一步（共{len(attachment_names)}步），"
            att_steps_hint += "加上汇总步和自检步。句式必须变换，不要每步都是\"阅读附件N，提取...\"。"
            att_steps_hint += "\n变换示例：先阅读附件1提取...判断... / 阅读附件2围绕...提取... / 打开附件3按...梳理... / 从附件4中提取...与...对照 / 基于附件5的...核算..."

        prompt = f"""为以下L2流程型题目生成{min_steps}-{max_steps}条做题关键步骤。

题目：{topic_text[:500]}
主流程：{main_workflow}
产物格式：{output_format}
{att_steps_hint}

要求的流程链（必须覆盖）：
{chr(10).join(f'{i+1}. {f}' for i, f in enumerate(required_flow[:10]))}

步骤结构要求：
- 前{len(attachment_names) if has_attachments else '4'}步：每个附件独立一步，说明从该附件提取什么
- 中间1-2步：建立分析框架、完成核心判断或测算
- 最后1步：汇总所有信息形成交付物并自检

书写要求：
- 非必要不打括号，需要额外说明直接写
- 每条步骤说清楚做什么即可，不用解释术语

句式要求（重要）：
- 每步的动词和句式必须变换，避免重复使用同一种表达
- 禁止每步都是"阅读附件N，提取..."的模板
- 变换方式：先阅读/阅读/打开/从...中提取/基于...核算/引用...评估/查阅...核对/以...为基准

直接输出步骤，每行一条，格式如\"1. 先阅读附件1...\"："""

        try:
            result = llm_client.chat("你是出题专家。", prompt, temperature=0.6, max_tokens=1000, json_mode=False)
            text = str(result).strip() if result else ""
            if text:
                # 更宽松的过滤：接受任何含数字编号或"第X步"的行
                steps = []
                for line in text.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    # 匹配 "1. xxx" / "1、xxx" / "1) xxx" / "第1步 xxx" / "- xxx"
                    import re as _re_s
                    if _re_s.match(r'^\d+[\.\、\)）]', line) or line.startswith("- ") or line.startswith("第"):
                        # ★ 保留编号前缀（如"1. "），不再去掉，确保输出格式有清晰分点
                        if _re_s.match(r'^\d+[\.\、\)）]\s*', line):
                            # 已经是 "1. xxx" 格式，直接保留
                            pass
                        elif line.startswith("- "):
                            line = line[2:].strip()
                        # 校验长度，过短的过滤掉
                        cleaned = line
                        if len(cleaned) > 10:
                            steps.append(cleaned)
                # 宽松接受: 7-16条
                if 7 <= len(steps) <= 16:
                    return steps[:max_steps]
                elif len(steps) >= 5:
                    print(f"    [L2-STEP] LLM生成{len(steps)}条（略少），补到{min_steps}条")
        except Exception as e:
            raise RuntimeError(f"L2步骤生成LLM调用失败: {e}")

    raise RuntimeError("L2步骤生成需要LLM客户端，但未提供")
