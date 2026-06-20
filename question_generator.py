"""
阶段二：完整题目生成 v3.1 — 单分析格式 + 全面自检
"""
import os
import json
import random
import re
from datetime import datetime
from llm_client import client
from config import (
    OUTPUT_FIELDS, DEFAULT_TASK_TYPE,
    SELF_CHECK_SYSTEM_PROMPT, SELF_CHECK_USER_PROMPT,
    BANNED_TASK_TYPES, MEDIA_BLOCKED_DOMAINS,
)


def build_stage2_prompt(topic, metadata, attachments, uid=""):
    """构建v3单分析格式题目生成Prompt"""
    is_l1 = topic.get("任务类型", "").startswith("L1")

    cat1 = topic.get("一级目录", "")
    cat2 = topic.get("二级目录", "")
    cat3 = topic.get("三级目录", "")

    actual_attachments = [a for a in attachments if a.get("下载状态") == "成功"]
    if not actual_attachments:
        att_desc_section = "\n## 本题无附件\n不得提及附件，所有信息从公开来源获取。"
        att_names = []
    else:
        att_desc_lines = []
        for i, a in enumerate(actual_attachments):
            fname = a.get("文件名", "")
            fmt = a.get("格式", "")
            domain = a.get("来源域名", "")
            title = a.get("来源标题", "")
            source_hint = _infer_source_from_domain(domain)
            content_preview = a.get("内容摘要", "")[:200]  # v3.2: 附件实际内容
            att_desc_lines.append(
                f"- 附件{i+1}：{fname}（{fmt}，下载自：{domain}，来源标题：{title[:80]}，来源推测：{source_hint}）"
            )
            if content_preview:
                att_desc_lines.append(f"  内容摘要：{content_preview}")
        att_desc = "\n".join(att_desc_lines)
        att_names = [a.get("文件名", "") for a in actual_attachments]
        att_desc_section = f"\n## 可用附件（{len(actual_attachments)}个，已读取真实内容）\n{att_desc}\n**L列格式要求**（每个附件）：附件N：《标题》\n链接：真实URL\n作用：25字左右说明此附件是干什么的。"

    source_orgs = []
    for a in actual_attachments:
        domain = a.get("来源域名", "")
        org = _infer_source_from_domain(domain)
        if org and org not in source_orgs:
            source_orgs.append(org)
    source_org_hint = "\n## 附件真实来源机构参考\n" + "\n".join(f"- {o}" for o in source_orgs) if source_orgs else ""

    if is_l1:
        att_fmt = ", ".join(set(a.get("格式", "") for a in actual_attachments)) if actual_attachments else ""
        if not actual_attachments:
            att_content = ""
        elif len(actual_attachments) == 1:
            att_content = "附件1：《报告完整标题》\n链接：https://真实URL\n作用：[25字左右说明此附件是干什么的]"
        else:
            parts = []
            for i, a in enumerate(actual_attachments):
                title = a.get('来源标题','报告')[:50] if a.get('来源标题') else '报告'
                url = a.get('来源URL','')
                parts.append(f"附件{i+1}：《{title}》\n链接：{url}\n作用：[25字左右说明此附件是干什么的]")
            att_content = "\n".join(parts)
        src_type = "附件" if actual_attachments else "公开来源"
        has_attach_rule = "有附件时场景围绕附件真实内容领域设计" if att_names else "无附件时分析基于公开信息，不虚构数据源"

        json_template = f"""{{{{
  "题目": "完整的题目文本，自然口语化，像真人求助",
  "任务概括": "15-25字概括核心任务",
  "任务类型": "L1探索型",
  "产物格式标签": "XLSX/Excel 或 DOCX/Word 或 HTML看板 或 JSON数据文件 或 PPTX演示文稿 或 Markdown简报",
  "产物内容（总结概括）": "~100字说明产出物核心内容",
  "附件格式标签": "{att_fmt}",
  "附件内容（总结概括）": "{att_content}",
  "做题关键步骤": ["1. 阅读附件，识别行业现状和市场规模等核心内容。", "2. 提取关键数据、趋势判断及对应证据。", "3. 对趋势分类，区分成熟趋势与早期趋势。"],
  "打分checklist": ["是否能提炼核心内容", "是否遗漏重要信息", "是否能引用附件中的具体数据或结论", "是否区分推断、事实、不确定信息"]
}}}}"""

        # === v3.3 去模板化：随机风格注入 ===
        import random as _random
        opening = _random.choice([
            "直接说事，不要任何铺垫，上来就讲问题和数据",
            "从时间紧迫感切入：月底前必须定下来，老板催了三次了",
            "从困惑和矛盾切入：数据越看越不对劲，团队意见不一",
            "从事儿本身切入：手头有个活，最近在做一个东西，开头就是事",
            "先讲具体数字再引出问题：今年营收跌了30%，转化率掉了5个点",
        ])
        tone = _random.choice([
            "务实简短：像老员工在交代工作，有话直说不废话",
            "专业直接：有事说事，不渲染不表演",
            "信息混乱需要理清：说法不一，希望有人帮忙梳理清楚",
            "问题导向：陈述清楚现状，要求明确产出",
        ])
        ending = _random.choice([
            "产物要求写得自然：给我一份XXX就行，出个XXX我用来看",
            "产物写在最后一句不经意地提：最后给我个XXX就行",
            "产物融入任务中：帮我做成XXX发给我",
        ])

        system_prompt = f"""你是{cat1}领域的一线从业者，正在给AI助手派活。直接、清楚、有事说事。

**本次风格要求：**
- 开头：{opening}
- 语气：{tone}
- 收尾：{ending}

## 题目写作风格（重要）

**像这样写——直接、清楚、不表演情绪：**
- "我有一份2025年中国西式快餐品类发展报告，请你帮我提炼几个内容..."
- "我和老婆在深圳做亚马逊，主营数码配件，年销售额大概1500万...我现在最想搞清楚几件事：1. ... 2. ..."
- "我们在做一个二次元卡牌RPG手游，战斗系统和美术已经推进了大半年，但商业化设计这块一直定不下来..."
- "我有一个亲戚2015年高考进了计算机专业。但随着AI爆发，他对未来很担忧...你能否给他拟一份学习路径和职业规划？"
- "我是一家互联网公司的UX设计师...参考我给你的资料，给我写一份UX文案设计的说明书，不要太多理论，直接告诉我实操。"
- "设计和前端团队想先看看组件库治理要不要启动...基于这三个附件做一个轻量探索...不要写完整迁移方案。"

**共同特征：**
- 开头直接说事，不用"2026年6月，某头部企业..."这种模板开篇
- 有真实细节：具体数字（1500万、180万）、具体角色（制作人、设计总监）、具体情境
- 任务可以分点列出（1. 2. 3.），但要自然——是真人在列自己想搞清楚的事
- 附件自然提及："参考我给你的资料""附件提供..."
- 口语化但专业："不要大厚本，要清晰实用""我自己对照着看、自己判断"

**风格红线：**
- ❌ 禁止过度渲染个人情绪（"焦头烂额""睡不着觉""心里没底""焦虑得不行""头疼""纠结""崩溃"）
- ❌ 禁止戏剧化表达（"简直""要命""疯了""绝望""老板下了死命令"）
- ❌ 禁止口语化的抱怨或命令（"别给我整那些虚头巴脑的""别整那些虚的理论"）
- ✅ 保持专业克制——有事说事，不需要表演情绪

**AI感禁区 — 绝对禁止：**
- ❌ "2026年6月，某头部企业的XX负责人正推进..."（模板开头）
- ❌ "请结合附件材料，完成一份不少于XXX字的..."（AI套话）
- ❌ "需在DDL前确定核心决策方向"（太书面）
- ❌ "重点关注...同时兼顾...此外还需..."（僵硬堆砌）
- ❌ "首先...其次...最后..."（硬编号）
- ❌ "背景约束：1. ... 2. ..."（分板块标签，禁止）
- ❌ "任务要求：请基于上述背景..."（禁止分板块）
- ❌ "输出要求：结构清晰..."（禁止分板块）

**应该这样写：**
- ✅ 开头直接说事，有具体数字、具体角色、具体困境
- ✅ 情况可以如实描述（deadline紧张、数据矛盾、决策两难），但不夸张不表演
- ✅ "我手头有份报告，你帮我看看" / "老板让我这周内搞清楚"
- ✅ "数据不太对劲，你帮我理一理" / "这个方向我拿不准"
- ✅ 一整段自然连下来，不分板块，不空行，不用冒号标签

**关键要求：**
- 有真实企业名（美团/腾讯/阿里/华为/小米/比亚迪/字节跳动/京东/瑞幸/海底捞/大疆等）或"某头部XX"
- 有具体数字（金额、百分比、人数、时长）
- 题目200-500字，一整段连下来，不分板块
- 产物只要一种格式（Word或PPT或Excel或HTML或Markdown，只选一个）
- 像在工作群里给同事发任务消息一样：直接、清楚、不说废话

## 质量铁律
- 真实企业名（美团/腾讯/阿里/华为/小米/比亚迪/字节跳动/京东/瑞幸/海底捞/大疆等）或"某头部XX"通用指代
- **绝对禁止编造虚构企业/游戏/品牌名**
- **题目中绝对不能出现"L1""L2""L3"字样**
- **禁止精准信息查询类任务**（纯查一个数字/日期/人名）
- **禁止纯公式计算类任务**（必须有分析判断）
- 只有时效性相关内容才写时间锚点，否则不要强加
- 题目前后统一：场景、任务、产物是同一件事
- 题目是纯文本，不要用Markdown格式符号
- 无附件时不要引用附件/附录

## 做题关键步骤（5-8条）
- 简单直接，编号列出，逻辑连贯
- 每一步说清楚做什么就行，不用写"原因""产出""衔接"
- 有附件时标注"从附件X提取Y"
- 格式示例：
  1. 阅读附件，识别行业现状、市场规模、竞争格局等核心内容。
  2. 提取报告中涉及的关键数据、趋势判断及对应证据。
  3. 对趋势进行分类，区分成熟趋势与早期趋势。
  ...

## 打分checklist（7-9条）
- 全部以"是否"开头，简单直接
- 与步骤对应，可验证
- 格式示例：
  1. 是否能提炼行业核心内容
  2. 是否遗漏重要趋势信息
  3. 是否能识别行业主要趋势
  4. 是否能引用附件中的具体数据或结论
  5. 是否区分推断、事实、不确定信息
  ...

## 附件内容格式（v3.2 重要）
- L列格式：**附件N：《标题》\n链接：真实URL\n作用：25字左右说明此附件是干什么的**
- **绝对禁止**输出"30字左右简介""YYYY年""此处填写""请替换为"等模板占位符
- J列使用附件真实文件名

## 输出JSON
{json_template}"""

        # 格式轮换：基于UID尾数分配不同格式
        _uid_for_fmt = uid if uid else metadata.get("uid", "")
        fmt_idx = int(uid.split("_")[-1]) % 6 if uid else 0
        FORMAT_ROTATION = [
            "XLSX格式测算表（数据分析类产物）",
            "DOCX格式操作指南或规范文档（流程说明类产物）",
            "HTML格式数据看板或交互页面（可视化展示类产物）",
            "PPTX格式演示文稿（策略汇报类产物）",
            "JSON格式结构化数据文件（数据交付类产物）",
            "Markdown格式分析简报（分析总结类产物）",
        ]
        format_hint = FORMAT_ROTATION[fmt_idx]

        user_prompt = f"""## 题目场景
- 一级目录：{cat1}
- 二级目录：{cat2}
- 三级目录：{cat3}
- 场景描述：{topic.get("场景描述", "")}
- 任务类型：{topic.get("任务类型", "L1探索型")}
- 核心决策：{topic.get("核心决策问题", "")}

## 元数据
- 专家年限：{metadata.get("专家年限", "3年")}
- 人类完成时间：{metadata.get("完成时间", "4h")}
{att_desc_section}
{source_org_hint}

## 写作要求
直接、清楚、有事说事。有具体场景、具体数字、具体角色。不渲染情绪，不表演。
题目200-500字。步骤5-8条，checklist 7-9条，简单有逻辑即可。非必要不打括号。

**产物格式（只输出一种格式）**：{format_hint}

**禁令**：不出现L1/L2/L3 | 不精准查询/纯公式 | 不编造虚构实体 | 不用Markdown符号 | 无附件不引用附件 | 题目前后统一 | 不分板块(禁止背景/任务/输出这种分段) | 产物只要一种格式

请直接输出JSON。"""

    else:
        system_prompt = f"""你是专业评测题设计专家。设计一道L2流程型题目。
领域：{cat1} > {cat2} > {cat3}。场景：{topic.get("场景描述", "")[:300]}。
输出JSON包含所有24字段。"""
        user_prompt = f"设计{cat3}相关的L2流程型题目。输出JSON。"

    return system_prompt, user_prompt


def _infer_source_from_domain(domain):
    """从域名推断来源机构类型"""
    if not domain:
        return "未知来源"
    domain_lower = domain.lower()
    if "gov.cn" in domain_lower or "stats" in domain_lower:
        return "政府/统计局网站"
    if "edu" in domain_lower or "ac." in domain_lower:
        return "学术/教育机构"
    if "who.int" in domain_lower or "un.org" in domain_lower:
        return "国际组织（WHO/UN）"
    if "caict" in domain_lower or "sae-china" in domain_lower:
        return "中国行业研究机构"
    if any(c in domain_lower for c in ["mckinsey", "bain", "deloitte", "pwc"]):
        return "咨询公司报告"
    if "wearesocial" in domain_lower or "storyblok" in domain_lower:
        return "第三方数据平台"
    if "nielsen" in domain_lower:
        return "市场研究机构"
    if "people.com.cn" in domain_lower or "xinhua" in domain_lower:
        return "官方媒体"
    if ".com" in domain_lower:
        return "商业/企业网站"
    if ".org" in domain_lower:
        return "组织机构网站"
    return f"网站（{domain[:30]}）"


def _extract_checklist_text(item: dict) -> str:
    """从checklist字典中提取有意义的文本，优先取check_item/criteria/指标等key"""
    # 优先匹配的key（按优先级排序）
    priority_keys = ["check_item", "criteria", "指标", "检查项", "是否", "question", "name"]
    for key in priority_keys:
        if key in item and str(item.get(key, "")).strip():
            return str(item[key]).strip()
    # 排除辅助字段，取最长的value
    skip_keys = {"id", "expected_result", "预期", "expected", "answer", "备注", "note"}
    best = ""
    for k, v in item.items():
        if k in skip_keys:
            continue
        sv = str(v).strip()
        if len(sv) > len(best):
            best = sv
    return best if best else str(item)


def _normalize_steps_and_checklist(question):
    """最终清理：确保步骤和checklist是干净的编号文本，不是Python列表或字典格式"""
    import ast
    for field in ["做题关键步骤", "打分checklist"]:
        raw = question.get(field, "")
        if not raw:
            continue

        # 1. 尝试解析Python列表字符串
        if isinstance(raw, str) and raw.strip().startswith('['):
            try:
                parsed = ast.literal_eval(raw)
                if isinstance(parsed, list):
                    raw = parsed
            except:
                pass

        # 2. 如果是list，转为编号文本
        if isinstance(raw, list):
            items = []
            for item in raw:
                if isinstance(item, dict):
                    # 优先取有意义的key，跳过id/expected_result等辅助字段
                    txt = _extract_checklist_text(item)
                elif isinstance(item, (int, float)):
                    continue
                else:
                    txt = str(item)
                txt = re.sub(r'^\d+[\.\、\)）]\s*', '', txt.strip())
                if txt and len(txt) > 5:  # 至少5个字符才有意义
                    items.append(txt)
            if items and len(items) >= 3:
                question[field] = "\n".join(f"{j+1}. {s}" for j, s in enumerate(items[:9]))
            elif items and field == "打分checklist" and len(items) < 7:
                # LLM输出的checklist太少，用fallback补充到7条
                fallback = [
                    "是否覆盖了题目中的核心任务",
                    "是否使用了题目中给定的关键数据和约束条件",
                    "是否完成了关键比较、归因或风险判断",
                    "是否区分了事实、合理推断和不确定信息",
                    "是否给出了明确的结论或判断",
                    "是否避免编造不存在的数据、链接、法规、附件或企业信息",
                    "是否保持产物格式与题目要求一致",
                ]
                question[field] = "\n".join(f"{j+1}. {s}" for j, s in enumerate(fallback[:9]))

        # 3. 字符串：先尝试解析为Python对象，再清理
        elif isinstance(raw, str):
            parsed = None
            stripped = raw.strip()
            # 尝试 ast.literal_eval（处理 '[{...}, ...]' 格式的字典列表）
            if stripped.startswith('[') and stripped.endswith(']'):
                try:
                    import ast as _ast
                    parsed = _ast.literal_eval(stripped)
                except Exception:
                    pass
            # 如果解析成功，用_extract_checklist_text处理
            if isinstance(parsed, list) and len(parsed) > 0:
                items = []
                for item in parsed:
                    if isinstance(item, dict):
                        txt = _extract_checklist_text(item)
                    elif isinstance(item, (int, float)):
                        continue
                    else:
                        txt = str(item)
                    txt = re.sub(r'^\d+[\.\、\)）]\s*', '', txt.strip())
                    if txt and len(txt) > 5:
                        items.append(txt)
                if items and len(items) >= 3:
                    question[field] = "\n".join(f"{j+1}. {s}" for j, s in enumerate(items[:9]))
                elif field == "打分checklist":
                    fallback = [
                        "是否覆盖了题目中的核心任务", "是否使用了题目中给定的关键数据和约束条件",
                        "是否完成了关键比较、归因或风险判断", "是否区分了事实、合理推断和不确定信息",
                        "是否给出了明确的结论或判断", "是否避免编造不存在的数据、链接、法规、附件或企业信息",
                        "是否保持产物格式与题目要求一致",
                    ]
                    question[field] = "\n".join(f"{j+1}. {s}" for j, s in enumerate(fallback[:9]))
            else:
                # 清理可能的列表字符串残留
                cleaned = raw.replace("['", "").replace("']", "").replace('["', '').replace('"]', '')
                cleaned = cleaned.replace("', '", "\n").replace('", "', "\n")
                if cleaned != raw:
                    lines = [l.strip() for l in cleaned.split('\n') if l.strip()]
                    question[field] = "\n".join(f"{j+1}. {l}" for j, l in enumerate(lines[:9]))
                else:
                    lines = [l.strip() for l in raw.split('\n') if l.strip()]
                    clean_lines = [re.sub(r'^\d+[\.\、\)）]\s*', '', l) for l in lines]
                    if len(clean_lines) > 9:
                        question[field] = "\n".join(f"{j+1}. {l}" for j, l in enumerate(clean_lines[:9]))


def _strip_markdown_formatting(text):
    """v3.1: 去除题目中的Markdown格式符号"""
    if not text:
        return text
    # 去除加粗 **text**
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    # 去除斜体 *text*
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    # 去除 __text__
    text = re.sub(r'__(.+?)__', r'\1', text)
    # 去除 ## 标题标记
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    # 去除 ~~删除线~~
    text = re.sub(r'~~(.+?)~~', r'\1', text)
    return text


def validate_single_analysis_format(question):
    """v3格式校验"""
    issues = []
    q_text = question.get("题目", "")
    if re.search(r"\n\s*\d+[\.\u3001\)）]", q_text):
        issues.append("包含编号子任务列表")
    # v3.2: 不再强制要求"请完成以下分析"和"产物："标记，适应自然口语化风格
    fictional = ["科技有限公司", "互娱", "云途", "星域", "素颜纪", "幻界", "幻星",
                 "闪购优鲜", "纪元", "天域", "灵境", "玄机", "时空", "传说", "重启",
                 "深渊回响", "归墟", "破晓", "无限", "星核", "源力", "幻境",
                 "星域传说", "星域互动", "时空裂痕", "永恒之塔", "暗影", "龙魂", "天启", "圣光"]
    for fp in fictional:
        if fp in q_text:
            issues.append(f"虚构实体: {fp}")
    # v3.1: 检测Markdown格式符号
    if re.search(r'\*\*', q_text):
        issues.append("题目中出现Markdown加粗符号 **")
    if re.search(r'(?<!\*)\*(?!\*)', q_text) and '**' not in q_text:
        issues.append("题目中出现Markdown斜体符号 *")
    if re.search(r'^#{1,6}\s', q_text, re.MULTILINE):
        issues.append("题目中出现Markdown标题符号 ##")
    # v3.1: 无附件时检测虚假附件/附录引用
    has_attachments = bool(question.get("相关附件", "").strip())
    if not has_attachments:
        false_refs = ["见附件", "见附录", "附件中", "附录中", "参考附件", "详见附件", "附件资料"]
        for ref in false_refs:
            if ref in q_text:
                issues.append(f"无附件题目中出现虚假引用: '{ref}'")
                break
    return issues


def _self_check(question, attachments, is_l1=False):
    """v3.1 质量自检 — 包含5条新规则"""
    issues = []
    q_text = question.get("题目", "")
    q_len = len(q_text)
    if is_l1:
        if q_len < 50:
            issues.append(f"L1题目过短（{q_len}字）")
        elif q_len > 1500:
            issues.append(f"L1题目过长（{q_len}字）")
    else:
        if q_len < 300:
            issues.append(f"L2题目过短（{q_len}字）")
    banned = ["你是一名", "假设你是", "请基于以上信息"]
    for phrase in banned:
        if phrase in q_text:
            issues.append(f"禁止模板表达: '{phrase}'")

    # === v3.1: 禁止L1/L2/L3字样出现在题目中 ===
    if re.search(r'[Ll]\s*[123]', q_text):
        issues.append("题目中出现L1/L2/L3字样")

    # === v3.1: 检测精准信息查询/简单查证 ===
    simple_markers = ["查一下", "查一查", "搜一下", "帮我查", "帮我搜"]
    for marker in simple_markers:
        if marker in q_text[:200]:
            issues.append(f"疑似简单查证题: '{marker}'")
            break

    # === v3.1: 检测纯公式计算类 ===
    calc_patterns = ["计算出", "计算公式", "套公式", "代入公式"]
    calc_count = sum(1 for p in calc_patterns if p in q_text)
    if calc_count >= 2 and "分析" not in q_text:
        issues.append("疑似纯公式计算类任务（缺乏分析判断要求）")

    if "2025" in q_text and "计划" in q_text[:500]:
        issues.append("过期时间锚点（2025年）")

    # === v3.1: 检测不合理时间锚点 ===
    time_anchors = re.findall(r'(2026年|2025年|2024年)\d*月', q_text)
    time_sensitive_keywords = ["报告", "数据", "政策", "法规", "趋势", "年报", "季报", "最新", "当前"]
    if time_anchors and not any(kw in q_text[:300] for kw in time_sensitive_keywords):
        issues.append("可能强加了不必要的时间锚点（题目内容似与时效性无关）")

    if is_l1 and re.search(r"\n\s*\d+[\.、\)）]", q_text):
        issues.append("包含编号子任务（v3要求单一分析段）")
    # v3.2: 不再强制要求"请完成以下分析"和"产物："标记
    concept_pairs = [("碳中和", "办活动"), ("ESG", "摆摊")]
    for big, small in concept_pairs:
        if big in q_text and small in q_text:
            issues.append(f"概念错位: {big}+{small}")
    fictional = ["科技有限公司", "互娱", "云途", "星域", "素颜纪", "幻界", "幻星",
                 "闪购优鲜", "纪元", "天域", "灵境", "玄机", "时空", "传说", "重启",
                 "深渊回响", "归墟", "破晓", "无限", "星核", "源力", "幻境",
                 "星域传说", "星域互动", "时空裂痕", "永恒之塔", "暗影", "龙魂", "天启", "圣光"]
    for fp in fictional:
        if fp in q_text:
            issues.append(f"疑似虚构实体: '{fp}'")
            break
    if not question.get("任务类型"):
        issues.append("任务类型为空")
    cl = question.get("打分checklist", "")
    if not cl or len(cl) < 20:
        issues.append("打分checklist缺失或过短")

    # === v3.1: 检查checklist是否包含解题思路/答案 ===
    if cl and len(cl) >= 20:
        answer_indicators = ["预期", "应包含", "正确答案", "正确解法", "应为", "应引用", "方案A", "方案B"]
        has_answer_hint = any(indicator in cl for indicator in answer_indicators)
        if not has_answer_hint:
            issues.append("打分checklist缺少解题思路或答案/预期（需包含'预期''应包含'等评分依据）")

    # === v3.1: 检测Markdown格式符号 ===
    if re.search(r'\*\*', q_text):
        issues.append("题目中出现Markdown加粗符号 **，应去除")
    if re.search(r'^#{1,6}\s', q_text, re.MULTILINE):
        issues.append("题目中出现Markdown标题符号 ##，应去除")

    # === v3.1: 无附件时检测虚假附件/附录引用 ===
    has_attachments = bool(question.get("相关附件", "").strip())
    if not has_attachments:
        false_refs = ["见附件", "见附录", "附件中", "附录中", "参考附件", "详见附件", "附件资料"]
        for ref in false_refs:
            if ref in q_text:
                issues.append(f"无附件题目中出现虚假引用: '{ref}'")
                break

    steps = question.get("做题关键步骤", "")
    step_count = len([s for s in steps.split("\n") if s.strip()])
    if step_count < 3:
        issues.append(f"关键步骤不足（{step_count}条）")
    if step_count > 10:
        issues.append(f"关键步骤过多（{step_count}条，应4-8条）")
    return issues


def _auto_fix(question, issues, topic, attachments):
    """自动修复"""
    system_prompt = """你是题目质量修复专家。修复已发现的问题。保留核心内容。"""
    user_prompt = f"""原始题目：
{json.dumps(question, ensure_ascii=False, indent=2)}
问题：
{chr(10).join(f"- {i}" for i in issues)}
输出修复后的JSON。"""
    try:
        result = client.chat(system_prompt, user_prompt, temperature=0.5, json_mode=True)
        return result
    except:
        return question


def _generate_fallback_question(topic, metadata, attachments, uid):
    """降级方案"""
    is_l1 = topic.get("任务类型", "").startswith("L1")
    cat1 = topic.get("一级目录", "")
    cat2 = topic.get("二级目录", "")
    cat3 = topic.get("三级目录", "")
    att_names = [a.get("文件名", "") for a in (attachments or [])]

    if is_l1:
        att_mention = "、".join(att_names) if att_names else ""
        q_text = f"""在2026年6月中，某头部企业在{cat3}领域正推进业务优化。需确定关键方案并给出建议。

请完成以下分析：
综合{"附件资料" if att_mention else "公开信息"}，分析当前业务状况，判断最优策略方向并提供具体建议。

产物：Markdown格式分析简报。需区分事实与推断，标注信息来源。"""
        steps = ["1. 理解任务背景与核心决策点", "2. 收集并梳理相关信息", "3. 分析关键数据维度", "4. 形成判断结论", "5. 撰写分析简报"]
        cl = ["1. 是否理解了核心决策问题？", "2. 是否区分了事实与推断？", "3. 是否存在幻觉编造？", "4. 关键结论是否有来源支撑？"]
    else:
        att_mention = "、".join(att_names)
        q_text = f"在{cat3}领域，处理{att_mention}等文件，完成分析任务。"
        steps = ["1. 读取附件", "2. 提取关键数据", "3. 分析对比", "4. 形成结论", "5. 撰写报告"]
        cl = ["1. 是否基于真实数据？", "2. 计算是否正确？", "3. 是否存在幻觉？"]

    return {
        "uid": uid, "题目": q_text,
        "任务类型": topic.get("任务类型", "L1探索型"),
        "题目领域一级目录": cat1, "题目领域二级目录": cat2, "题目领域三级目录": cat3,
        "任务概括": topic.get("场景摘要", "分析任务"),
        "出题人的工作年限": metadata.get("专家年限", "3年"),
        "人类所需完成时间": metadata.get("完成时间", "4h"),
        "相关附件": "\n".join(att_names) if att_names else "",
        "附件格式标签": ", ".join(set(a.get("格式", "") for a in (attachments or []))) if attachments else "",
        "附件内容（总结概括）": "",
        "产物格式标签": "Markdown",
        "产物内容（总结概括）": "分析简报",
        "做题关键步骤": "\n".join(steps),
        "打分checklist": "\n".join(cl),
        "标注专家姓名": "陈嘉豪",
        "内部质检": "", "原因": "", "质检员": "",
        "是否修改": "", "是否提交": "",
        "日期": "", "标注人员": "",
        "_附件详情": attachments or [],
    }


def self_check_full(question, attachments=None):
    """
    v3.1 Phase 3.5 — 使用LLM对题目、做题步骤、打分checklist进行全面自检。
    检查规则来自config.SELF_CHECK_SYSTEM_PROMPT。
    返回: (passed: bool, report: str, fixed_question: dict or None)
    """
    q_text = question.get("题目", "")
    steps_text = question.get("做题关键步骤", "")
    checklist_text = question.get("打分checklist", "")
    task_type = question.get("任务类型", "")
    cat1 = question.get("题目领域一级目录", "")
    cat2 = question.get("题目领域二级目录", "")
    cat3 = question.get("题目领域三级目录", "")
    has_attachments = bool(question.get("相关附件", "").strip())

    categories = f"{cat1} > {cat2} > {cat3}"

    user_prompt = SELF_CHECK_USER_PROMPT.format(
        question_text=q_text,
        steps_text=steps_text,
        checklist_text=checklist_text,
        categories=categories,
        task_type=task_type,
        has_attachments="是" if has_attachments else "否",
    )

    try:
        result = client.chat(
            SELF_CHECK_SYSTEM_PROMPT,
            user_prompt,
            temperature=0.3,
            max_tokens=8000,
            json_mode=False,
        )

        report = str(result) if result else ""

        # 判断总体结论 — 从报告末尾找"总体判断"
        report_clean = report.replace('\r', '')
        last_judge = report_clean.rfind("总体判断")
        if last_judge >= 0:
            judge_section = report_clean[last_judge:last_judge+80]
            if "通过" in judge_section and "不通过" not in judge_section:
                return True, report, None
            elif "需修改" in judge_section:
                # 尝试让LLM修复
                fix_prompt = f"""以下是自检报告。请根据报告中的问题，修复原始题目的JSON。

## 原始题目JSON：
{json.dumps(question, ensure_ascii=False, indent=2)}

## 自检报告：
{report}

## 要求
请根据自检报告中的每一条"不通过"项逐一修复。输出完整的修复后JSON。"""
                try:
                    fixed = client.chat(
                        "你是题目质量修复专家。根据自检报告修复题目。",
                        fix_prompt,
                        temperature=0.4,
                        max_tokens=12000,
                        json_mode=True,
                    )
                    if fixed and isinstance(fixed, dict) and fixed.get("题目"):
                        return True, report, fixed
                except:
                    pass
                return False, report, None
        return False, report, None

    except Exception as e:
        print(f"    [WARN] 全面自检LLM调用失败: {e}")
        return False, f"自检异常: {e}", None


def generate_full_question(topic, metadata, attachments, uid, temperature=0.82):
    """完整题目生成入口，v3.3支持动态temperature"""
    try:
        is_l1 = topic.get("任务类型", "").startswith("L1")
        metadata["uid"] = uid  # 传递uid用于格式轮换
        system_prompt, user_prompt = build_stage2_prompt(topic, metadata, attachments, uid)
        result = client.chat(system_prompt, user_prompt, temperature=temperature, max_tokens=12000, json_mode=True)

        actual_attachments = [a for a in attachments if a.get("下载状态") == "成功"]
        att_names = [a.get("文件名", "") for a in actual_attachments]

        steps_raw = result.get("做题关键步骤", [])
        # 处理LLM返回Python列表字符串的情况
        if isinstance(steps_raw, str) and steps_raw.strip().startswith('['):
            try:
                import ast
                steps_raw = ast.literal_eval(steps_raw)
            except:
                pass
        if isinstance(steps_raw, list):
            steps_text = "\n".join(f"{j+1}. {s}" for j, s in enumerate(steps_raw))
        else:
            steps_text = str(steps_raw)

        checklist_raw = result.get("打分checklist", [])
        # 处理LLM返回Python列表字符串的情况
        if isinstance(checklist_raw, str) and checklist_raw.strip().startswith('['):
            try:
                import ast
                checklist_raw = ast.literal_eval(checklist_raw)
            except:
                pass
        if isinstance(checklist_raw, list):
            clean_items = []
            for c in checklist_raw:
                if isinstance(c, dict):
                    # 字典格式 → 提取指标名或转简单格式
                    item = c.get("指标", c.get("是否", str(c)))
                    if not item.startswith("是否"):
                        item = f"是否{item}"
                    clean_items.append(item)
                else:
                    s = str(c).strip()
                    clean_items.append(s)
            checklist_text = "\n".join(f"{j+1}. {c}" for j, c in enumerate(clean_items))
        else:
            checklist_text = str(checklist_raw)

        question = {
            "uid": uid,
            "题目": result.get("题目", ""),
            "任务类型": "L1探索型",
            "题目领域一级目录": topic.get("一级目录", ""),
            "题目领域二级目录": topic.get("二级目录", ""),
            "题目领域三级目录": topic.get("三级目录", ""),
            "任务概括": result.get("任务概括", ""),
            "出题人的工作年限": metadata.get("专家年限", "3年"),
            "人类所需完成时间": metadata.get("完成时间", "4h"),
            "相关附件": "\n".join(att_names) if att_names else "",
            "附件格式标签": result.get("附件格式标签", ""),
            "附件内容（总结概括）": result.get("附件内容（总结概括）", ""),
            "产物格式标签": result.get("产物格式标签", ""),
            "产物内容（总结概括）": result.get("产物内容（总结概括）", ""),
            "做题关键步骤": steps_text,
            "打分checklist": checklist_text,
            "标注专家姓名": "陈嘉豪",
            "内部质检": "", "原因": "", "质检员": "",
            "是否修改": "", "是否提交": "",
            "日期": "", "标注人员": "",
            "_附件详情": attachments,
        }

        if not actual_attachments:
            question["相关附件"] = ""
            question["附件格式标签"] = ""
            question["附件内容（总结概括）"] = ""

        # 修正任务概括：确保基于实际题目内容
        task_summary = question.get("任务概括", "").strip()
        q_text_for_summary = question.get("题目", "")
        if not task_summary or len(task_summary) < 8 or task_summary in ["分析任务", "评估任务", "决策分析"]:
            # 优先提取第一句完整句子作为概括
            import re as _re_s
            sentences = _re_s.split(r'[。；]', q_text_for_summary[:200])
            if sentences and len(sentences[0].strip()) > 10:
                fallback = sentences[0].strip()[:60]
            else:
                fallback = q_text_for_summary[:30].rstrip("，。、") + "..."
            question["任务概括"] = fallback
            print(f"    [FIX] 任务概括已修正: {fallback}")

        # === v3.1: 后处理 — 去除Markdown格式符号 ===
        q_text = question.get("题目", "")
        original_q = q_text
        q_text = _strip_markdown_formatting(q_text)
        # 无附件时去除虚假附件/附录引用
        if not actual_attachments:
            false_refs = ["（具体数据见附录背景材料）", "（详见附件）", "（见附件）", "（见附录）",
                          "见附件数据", "参考附件", "附件中提到的", "附录中"]
            for ref in false_refs:
                q_text = q_text.replace(ref, "")
        if q_text != original_q:
            question["题目"] = q_text
            print(f"    [CLEAN] 已去除Markdown符号/虚假引用")

        issues = _self_check(question, attachments, is_l1)
        if issues:
            print(f"    [WARN] 自检发现{len(issues)}个问题，修复中...")
            fixed = _auto_fix(question, issues, topic, attachments)
            if fixed and isinstance(fixed, dict):
                for k in ["题目", "任务概括", "产物格式标签", "产物内容（总结概括）",
                          "做题关键步骤", "打分checklist", "附件格式标签", "附件内容（总结概括）"]:
                    if k in fixed:
                        question[k] = fixed[k]

        for field in ["内部质检", "原因", "质检员", "是否修改", "是否提交", "日期", "标注人员"]:
            question[field] = ""

        # v3.2: 强制修正L列 — 确保所有附件都输出简介+URL，清理双句号
        if actual_attachments:
            l_col = question.get("附件内容（总结概括）", "")
            placeholder_markers = ["25字左右说明此附件是干什么的", "30字左右简介", "YYYY年", "请替换为", "请填写真实来源", "此处填写", "30字简介", "[25字", "25字左右"]
            has_placeholder = any(m in l_col for m in placeholder_markers)

            # 检查L列是否缺少某个附件
            missing_attachments = []
            for i, a in enumerate(actual_attachments):
                real_url = a.get("来源URL", "")
                if real_url and real_url not in l_col:
                    missing_attachments.append(i)

            if has_placeholder or missing_attachments:
                if has_placeholder:
                    print(f"    [WARN] L列存在模板占位符，基于附件真实内容重新生成...")
                if missing_attachments:
                    print(f"    [FIX] L列缺少{len(missing_attachments)}个附件的URL，补充中...")

                # 重新生成完整的L列（覆盖所有附件）
                parts = []
                for i, a in enumerate(actual_attachments):
                    real_url = a.get("来源URL", "")
                    domain = a.get("来源域名", "")
                    fmt = a.get("格式", "")
                    source_hint = _infer_source_from_domain(domain)
                    content_preview = a.get("内容摘要", "")[:200]
                    title_text = (a.get("来源标题") or "报告")[:50]

                    # 生成30字简介
                    if content_preview and len(content_preview) > 50:
                        try:
                            desc_result = client.chat(
                                "你是文档摘要专家。用30字左右介绍此附件内容与用途，只输出简介。",
                                f"内容：{content_preview}",
                                temperature=0.3, max_tokens=100, json_mode=False,
                            )
                            content_desc = str(desc_result).strip()[:60] if desc_result else f"{source_hint}相关报告"
                        except Exception:
                            content_desc = f"关于{title_text[:30]}的{source_hint}资料" if title_text else f"{source_hint}相关报告"
                    else:
                        content_desc = f"关于{title_text[:30]}的{source_hint}资料" if title_text else f"{source_hint}相关报告"

                    year = datetime.now().year
                    parts.append(
                        f"附件{i+1}：{year}年{fmt.upper()}格式《{title_text}》，"
                        f"{content_desc}。"
                        f"数据来源：{source_hint}。"
                        f"附件链接：{real_url}"
                    )

                question["附件内容（总结概括）"] = "\n".join(parts)
                print(f"    [FIX] L列已重新生成，覆盖{len(parts)}个附件")

        # v3.3: 清理双句号和常见标点问题
        for field in ["题目", "附件内容（总结概括）", "任务概括", "产物内容（总结概括）"]:
            val = question.get(field, "")
            if val:
                # 双句号 → 单句号
                val = re.sub(r'。。+', '。', val)
                # 句号后缺空格不处理（中文不需要），但连续标点清理
                val = re.sub(r'。。', '。', val)
                val = re.sub(r'，，', '，', val)
                # 末尾多余句号
                val = re.sub(r'。+$', '。', val)
                question[field] = val

        # v3.2 最终清理：确保步骤和checklist格式干净
        _normalize_steps_and_checklist(question)

        return question

    except Exception as e:
        print(f"    [FAIL] 题目生成失败: {e}")
        return _generate_fallback_question(topic, metadata, attachments, uid)


def _fix_attachment_urls(question, attachments):
    """v3.3: 确保L列覆盖所有附件 — 缺失的补充，错误的替换，URL不匹配的重建"""
    if not attachments:
        return
    actual = [a for a in attachments if a.get("下载状态") == "成功"]
    if not actual:
        return

    l_col = question.get("附件内容（总结概括）", "")
    import re as _re

    # 检查L列是否每个附件都有URL
    all_present = True
    for a in actual:
        real_url = a.get("来源URL", "")
        if real_url and real_url not in l_col:
            all_present = False
            break

    # 检查是否有占位符
    placeholder_markers = ["25字左右说明此附件是干什么的", "30字左右简介", "YYYY年", "请替换为", "请填写真实来源", "此处填写", "30字简介", "[25字", "25字左右"]
    has_placeholder = any(m in l_col for m in placeholder_markers)

    if not l_col or has_placeholder or not all_present:
        # 完整重建L列 — 新格式：附件N：《标题》\n链接：URL\n作用：25字简介
        parts = []
        for i, a in enumerate(actual):
            real_url = a.get("来源URL", "")
            domain = a.get("来源域名", "")
            fmt = a.get("格式", "")
            source_hint = _infer_source_from_domain(domain)
            title_text = (a.get("来源标题") or "报告")[:60]
            content_preview = a.get("内容摘要", "")[:200]

            if content_preview and len(content_preview) > 50:
                try:
                    from llm_client import client
                    desc_result = client.chat(
                        "你是文档摘要专家。用25字左右介绍此附件的内容与用途，只输出简介，不加前缀。",
                        f"内容：{content_preview}",
                        temperature=0.3, max_tokens=80, json_mode=False,
                    )
                    content_desc = str(desc_result).strip()[:50] if desc_result else f"{source_hint}相关报告"
                except Exception:
                    content_desc = f"关于{title_text[:30]}的{source_hint}资料"
            else:
                content_desc = f"关于{title_text[:30]}的{source_hint}资料" if title_text else f"{source_hint}相关报告"

            parts.append(
                f"附件{i+1}：《{title_text}》\n"
                f"链接：{real_url}\n"
                f"作用：{content_desc}"
            )

        question["附件内容（总结概括）"] = "\n".join(parts)
        if has_placeholder:
            print(f"    [FIX-URL] 占位符检测 → 重建{len(parts)}个附件的L列")
        else:
            print(f"    [FIX-URL] URL缺失 → 补充{len(parts)}个附件的完整L列")
        return

    # 有L列且无占位符，只做URL替换+标点清理
    fixed = l_col
    for a in actual:
        real_url = a.get("来源URL", "")
        if not real_url:
            continue
        url_pattern = r'https?://[^\s，。）\)】]+'
        urls_in_l = _re.findall(url_pattern, fixed)
        for found_url in urls_in_l:
            if real_url not in found_url and found_url not in real_url:
                fixed = fixed.replace(found_url, real_url)
                print(f"    [FIX-URL] {found_url[:50]}... → {real_url[:50]}...")

    # 清理双句号
    fixed = _re.sub(r'。。+', '。', fixed)
    fixed = _re.sub(r'。+$', '。', fixed)

    if fixed != l_col:
        question["附件内容（总结概括）"] = fixed
