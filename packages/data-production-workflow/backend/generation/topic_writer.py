"""
v3.3 题目写作器 — 基于骨架+风格变量+禁区检测写题面
"""
import os
from typing import Dict, List, Tuple


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def generate_topic_from_skeleton(
    skeleton: Dict,
    attachments: List[Dict],
    llm_client=None,
) -> Tuple[bool, str, List[str]]:
    """
    基于骨架写题面。如果提供了llm_client则用LLM，否则用规则生成框架。
    返回 (success, topic_text, issues)
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ai_smell_config = load_yaml_config(os.path.join(BASE, "config", "ai_smell_ban_rules.yaml"))

    opening = skeleton.get("opening_mode", "直接说事")
    tone = skeleton.get("tone", "务实简短")
    ending = skeleton.get("ending_mode", "产物自然带出")
    rhythm = skeleton.get("sentence_rhythm", "数字开场，问题收束")
    role = skeleton.get("role", "业务负责人")
    conflict = skeleton.get("core_conflict", "")
    task = skeleton.get("single_core_task", "")
    output_fmt = skeleton.get("output_format", "DOCX/Word")
    numbers = skeleton.get("specific_numbers", [])
    constraints = skeleton.get("internal_constraints", [])
    has_atts = skeleton.get("_has_attachments", False)

    # 构建写作prompt
    ban_phrases = ai_smell_config.get("hard_ban_phrases", [])[:10]
    ban_list = "、".join(f"'{p}'" for p in ban_phrases[:8])

    system_prompt = f"""你是{role}，正在给AI助手布置一个真实的工作任务。

风格要求：
- 开头方式：{opening}
- 语气：{tone}
- 收尾：{ending}
- 句式节奏：{rhythm}

题目要求：
- 一整段自然连下来，不分板块，不空行，不用"背景："等标签
- 200-500字
- 有具体数字（{', '.join(numbers) if numbers else '根据场景补充'}）
- 产物：{output_fmt}，只输出一种格式
- 像在工作群里给同事发任务消息：直接、清楚、不说废话

风格红线：
- 禁止过度渲染个人情绪（如"焦头烂额""睡不着觉""心里没底""焦虑得不行""头疼""纠结"）
- 禁止戏剧化表达（如"简直""要命""崩溃""疯了""绝望"）
- 禁止口语化过重的抱怨（如"别给我整那些虚头巴脑的""别整那些虚的理论"）
- 保持专业克制，有事说事，不需要表演情绪

绝对禁止使用这些词：{ban_list}

用自然的方式写出题目正文。直接输出题目文本，不加前缀和解释。"""

    user_prompt = f"""场景：{skeleton.get('business_context', '')}
角色：{role}
核心决策：{conflict}
核心任务：{task}
约束条件：{', '.join(constraints) if constraints else '无'}
有附件：{'是' if has_atts else '否'}
产物格式：{output_fmt}

请直接输出题目正文："""

    if llm_client:
        try:
            result = llm_client.chat(system_prompt, user_prompt, temperature=0.82, max_tokens=800, json_mode=False)
            topic_text = str(result).strip() if result else ""
            if topic_text:
                # 检测AI感
                from backend.guards.ai_smell_detector import detect_ai_smell, normalize_ai_smell_result
                _ai = normalize_ai_smell_result(detect_ai_smell(topic_text))
                return True, topic_text, _ai["all_issues"]
        except Exception:
            pass

    # Fallback: 规则生成
    num_str = numbers[0] if numbers else "营收下滑"
    topic_text = f"{num_str}，{role}面临{conflict}。需要{task}。请输出{output_fmt}格式。"
    return False, topic_text, ["规则生成fallback，非LLM写作"]
