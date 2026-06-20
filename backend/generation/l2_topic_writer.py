"""
v3.3 L2题目写作器 — 流程型，生成真实业务委托，严禁输出配置字段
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


# 绝对禁止在题目正文中出现的配置字段标签
CONFIG_FIELD_BLACKLIST = [
    "主流程：", "核心目标：", "约束：", "产物：", "约束条件：",
    "处理不确定信息：", "防编造边界：", "产物格式：", "产物内容：",
    "核心目标：。", "核心目标：.", "核心目标：,",
    "关键约束：", "输出格式：", "输出内容：",
]


def _has_config_leakage(text: str) -> Tuple[bool, List[str]]:
    """检测题目正文是否泄露了配置字段标签"""
    leaks = []
    for kw in CONFIG_FIELD_BLACKLIST:
        if kw in text:
            leaks.append(kw)
    return len(leaks) > 0, leaks


def generate_l2_topic(
    skeleton: Dict,
    attachments: List[Dict],
    llm_client=None,
) -> Tuple[bool, str, List[str]]:
    """
    基于L2骨架写流程型题面。严禁输出配置字段标签。
    返回 (success, topic_text, issues)
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    style_config = load_yaml_config(os.path.join(BASE, "config", "l2_style_rules.yaml"))

    l2_style = style_config.get("l2_topic_style", {})
    forbidden = l2_style.get("forbidden_templates", [])
    forbidden_emo = l2_style.get("forbidden_emotional", [])

    attachment_names = skeleton.get("attachments_needed", [])
    attachment_roles = skeleton.get("attachment_roles", {})
    has_atts = skeleton.get("_has_attachments", False)

    cat1 = skeleton.get("domain_level_1", "")
    cat2 = skeleton.get("domain_level_2", cat1)
    cat3 = skeleton.get("domain_level_3", cat1)
    main_workflow = skeleton.get("main_workflow", "")
    single_goal = skeleton.get("single_core_goal", "")
    output_format = skeleton.get("output_format", "DOCX/Word")
    output_content = skeleton.get("output_content", "")
    constraints = skeleton.get("key_constraints", [])
    failure = skeleton.get("failure_handling", "不确定信息标注为待核验，不得编造")
    no_fab = skeleton.get("no_fabrication_boundary", "禁止编造数据、法规、链接、公司名")

    if llm_client:
        forbidden_list = "、".join(f"'{f}'" for f in forbidden[:5])
        emo_list = "、".join(f"'{e}'" for e in forbidden_emo[:5])

        system_prompt = f"""你是{cat1}领域的从业者，正在给AI助手交代一个真实的可交付业务流程。

核心定位：AI完成底稿，关键判断人把关。

## 题目结构（一整段，不空行，不分板块，不要任何字段标签）

1. 真实场景切入 — 有具体人物/部门/机构 + 具体困境 + 具体数字
2. 材料状态 — 手头有哪些材料，各自覆盖什么维度
3. 核心任务 — 要把这些材料整理成什么、交付给谁
4. 产物要求 — 文件名+格式+主要章节

## 写法示例（学结构，不抄文字）

【教育类示例】
理工学院这轮本科培养方案修订卡在一个问题上：AI工具已经能帮学生完成代码、文献综述和基础建模，但计算机、应用数学等传统优势专业的招生咨询量反而在下降。教务处手里有高等教育AI发展报告、学生评价案例、AI+课程改革材料、计算机与金融课程改革论文、AI技术认证指南等材料，但现在只是散的，没法直接拿给校务会讨论。请把这些材料整理成一份可编辑的Word战略报告，围绕"AI增强学习能力"如何进入招生评价、课程体系、学分认证和校企能力凭证四个环节，设计一套面向2026—2035年的本科教育重构方案。报告要包含危机诊断、AI增强学习潜能评估工具、计算机科学与金融工程能力图谱、动态学分机制、校企认证方案、三阶段路线图和风险预案；关键判断要回到附件或可核验来源，不确定内容单列待核验清单，不要编造学校数据或企业招聘结论。

【法律类示例】
2025年12月11日下午约16时，上海市一名即时配送骑手在接单配送途中因路面湿滑刹车失控摔伤。事故造成右膝前交叉韧带断裂，住院10天，医疗费共计34600元。受伤骑手32岁，四川达州人，自2022年起在上海通过达达平台接单，与A公司签有灵活用工合作协议。事故后A公司以协议约定不存在劳动关系为由拒绝承担工伤责任，保险公司仅垫付22000元。骑手B面临三条赔偿路径：工伤待遇（需先确认劳动关系）、人身损害赔偿（需考虑次要责任因素）、职业伤害保障试点（需确认上海是否已纳入）。三条路径前置条件不同，可能存在排斥关系。请用附件中的劳动关系认定政策、工伤保险条例、职业伤害保障试点规定、骑手劳动关系认定典型案例、上海市地方规定和赔偿标准文件，出一份《骑手B的工伤责任主体认定分析报告》，Word格式，包含劳动关系认定意见、工伤/试点路径适用性分析、两条路径赔偿金额测算对比和最优主张建议。赔偿测算所用标准必须可追溯到附件或公开规则，无法确认的事项单独列为待核验。

## 绝对禁止
- 输出"主流程：""核心目标：""约束：""产物：""产物格式："等任何配置字段标签
- 模板表达：{forbidden_list}
- 情绪渲染：{emo_list}
- "背景：""任务要求：""输出要求："等分板块标签
- 逐条介绍每个附件"""

        # 构建附件提示 — 含真实内容摘要
        attachment_hint = ""
        if has_atts and attachments:
            att_parts = []
            for i, att in enumerate(attachments):
                if att.get("下载状态") != "成功":
                    continue
                fname = att.get("文件名", "")
                content_desc = att.get("内容描述", "")
                content_preview = att.get("内容摘要", "")[:150]
                if content_preview:
                    att_parts.append(f"附件{i+1}：《{fname}》\n  内容摘要：{content_preview}")
                elif content_desc:
                    att_parts.append(f"附件{i+1}：《{fname}》\n  用途：{content_desc}")
                else:
                    att_parts.append(f"附件{i+1}：《{fname}》")
            if att_parts:
                attachment_hint = "\n附件材料（含真实内容摘要，基于内容设计场景）：\n" + "\n".join(att_parts)
                attachment_hint += "\n\n题目中场景必须围绕附件的真实内容领域设计，不要凭空编造场景。"

        user_prompt = f"""场景领域：{cat1} / {cat2} / {cat3}
主流程：{main_workflow}
核心任务：{single_goal}
产物格式：{output_format}
产物内容方向：{output_content[:200]}
{attachment_hint}

请按示例风格写题目正文（一整段自然语言，不分板块，不空行，不出现任何配置字段标签如"主流程："）："""

        try:
            result = llm_client.chat(system_prompt, user_prompt, temperature=0.82, max_tokens=1500, json_mode=False)
            topic_text = str(result).strip() if result else ""
            if topic_text and len(topic_text) >= 200:
                # 检测配置字段泄露
                has_leak, leaks = _has_config_leakage(topic_text)
                if has_leak:
                    return False, topic_text, [f"[HARD] 配置字段泄露: {leaks}"]

                from backend.guards.ai_smell_detector import detect_ai_smell, normalize_ai_smell_result
                _ai = normalize_ai_smell_result(detect_ai_smell(topic_text))
                has_smell = _ai["has_ai_smell"]
                smell_issues = _ai["all_issues"]

                l2_issues = []
                for fw in forbidden_emo:
                    if fw in topic_text:
                        l2_issues.append(f"[L2_FORBIDDEN] 情绪渲染: '{fw}'")
                for ft in forbidden:
                    if ft in topic_text and len(ft) > 5:
                        if ft in topic_text:
                            l2_issues.append(f"[L2_FORBIDDEN] 模板表达: '{ft}'")

                return True, topic_text, smell_issues + l2_issues
        except Exception as e:
            raise RuntimeError(f"L2题目生成LLM调用失败: {e}")

    raise RuntimeError("L2题目生成需要LLM客户端，但未提供")
