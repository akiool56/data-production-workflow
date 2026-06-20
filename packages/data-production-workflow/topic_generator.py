"""
阶段一：二期选题生成 - 支持L1探索型 + L2流程型，自然语言表达
"""
import json
import random
from config import (
    CATEGORIES, CATEGORIES_V1, SENTENCE_PATTERNS, BANNED_PATTERNS,
    DEFAULT_TASK_TYPE, MIN_EXPERT_YEARS, L1_DEFAULTS, L2_DEFAULTS,
)
from llm_client import client


def get_all_category_paths(priority="all"):
    """获取所有三级目录路径"""
    paths = []
    for cat1, cat1_data in CATEGORIES.items():
        for cat2, cat3_list in cat1_data["二级"].items():
            for cat3 in cat3_list:
                paths.append({
                    "一级目录": cat1, "二级目录": cat2, "三级目录": cat3,
                    "priority": cat1_data.get("priority", "high"),
                })
    for cat1, cat1_data in CATEGORIES_V1.items():
        for cat2, cat3_list in cat1_data["二级"].items():
            for cat3 in cat3_list:
                paths.append({
                    "一级目录": cat1, "二级目录": cat2, "三级目录": cat3,
                    "priority": cat1_data.get("priority", "low"),
                })
    if priority == "high":
        return [p for p in paths if p["priority"] == "high"]
    elif priority == "low":
        return [p for p in paths if p["priority"] == "low"]
    return paths


def generate_topic_batch(n=5, used_scenarios=None, used_patterns=None, task_type=None):
    """生成一批选题 - 支持L1/L2"""
    if used_scenarios is None:
        used_scenarios = set()
    if used_patterns is None:
        used_patterns = []
    if task_type is None:
        task_type = DEFAULT_TASK_TYPE

    # 获取任务类型默认参数
    is_l1 = "L1" in task_type

    # 新类目占70%，旧类目占30%
    n_high = max(1, int(n * 0.7))
    n_low = n - n_high
    high_paths = get_all_category_paths("high")
    low_paths = get_all_category_paths("low")

    selected_high = random.sample(high_paths, min(n_high * 2, len(high_paths)))
    selected_low = random.sample(low_paths, min(n_low * 2, len(low_paths)))

    seen_cat2 = set()
    diversified = []
    for p in selected_high:
        key = (p["一级目录"], p["二级目录"])
        if key not in seen_cat2:
            diversified.append(p)
            seen_cat2.add(key)
        if len(diversified) >= n:
            break
    if len(diversified) < n:
        for p in selected_low:
            key = (p["一级目录"], p["二级目录"])
            if key not in seen_cat2:
                diversified.append(p)
                seen_cat2.add(key)
            if len(diversified) >= n:
                break

    available_patterns = [p for p in SENTENCE_PATTERNS if p not in used_patterns[-5:]]
    if len(available_patterns) < len(diversified):
        available_patterns = SENTENCE_PATTERNS.copy()
    assigned_patterns = random.sample(available_patterns, min(len(available_patterns), len(diversified)))

    topics = []
    retry_queue = list(zip(diversified, assigned_patterns))
    max_attempts = n * 3  # 最多尝试3倍数量

    for attempt in range(max_attempts):
        if len(topics) >= n:
            break
        if not retry_queue:
            # 用新类目补充
            extra_high = random.sample(high_paths, min(n, len(high_paths)))
            for p in extra_high:
                key = (p["一级目录"], p["二级目录"])
                if key not in seen_cat2:
                    seen_cat2.add(key)
                    pat = random.choice(SENTENCE_PATTERNS)
                    retry_queue.append((p, pat))

        cat_path, pattern = retry_queue.pop(0)
        idx = len(topics) + 1
        print(f"  [GEN] 选题 {idx}/{n}: {cat_path['三级目录']} ({pattern}) [{task_type}]")
        result = _generate_single_topic(cat_path, pattern, used_scenarios, task_type)
        if result:
            result["句式"] = pattern
            result["任务类型"] = task_type
            topics.append(result)
            used_scenarios.add(result.get("场景摘要", ""))
        else:
            # 失败不丢弃，放回队尾重试（用不同pattern）
            pattern = random.choice([p for p in SENTENCE_PATTERNS if p != pattern])
            retry_queue.append((cat_path, pattern))

    return topics


def _generate_single_topic(cat_path, pattern, used_scenarios, task_type="L2流程型"):
    """调用LLM生成单个选题 - 支持L1/L2"""
    cat1 = cat_path["一级目录"]
    is_l1 = "L1" in task_type

    from config import EXPERT_PROFILES
    profile_key = None
    for key in EXPERT_PROFILES:
        if key in cat1 or cat1 in key:
            profile_key = key
            break
    expert_roles = EXPERT_PROFILES.get(profile_key, ["资深从业者"])

    if is_l1:
        # =========== L1 探索型 Prompt（培训质量标准版） ===========
        system_prompt = f"""你是{cat1}领域的一线从业者，需要为一道L1探索型评测题设计业务场景。

## 场景设计要求（核心质量标准）

### 1. 核心任务聚焦
- 场景必须围绕**一个核心决策/判断任务**（如"判断咖啡档口是否进入"）
- 所有子任务服务于该核心任务，**禁止多任务堆砌**

### 2. 背景数据具体
- 背景描述必须包含**具体的数据支撑**（如经营数据/市场规模/成本构成/租金数据等）
- 严禁仅"有资料"无具体内容

### 3. 时间锚点准确
- 使用**当前时间（2026年6月）或未来时间**
- 禁用"计划于2025年启动"等过期时间

### 4. 地点信息明确
- 涉及位置查询时必须给出**具体可查的地点**（如"坐落于杭州市上城区富春路"）

### 5. 角色设定明确
- 设定**具体角色**（如"运营负责人"、"社区工作人员"、"投资经理"）
- 基于真实工作场景设计任务，避免不切实际的场景

### 6. 概念匹配
- 宏观概念（如"碳中和"）不套用在微观场景（如"办一场活动"）上

### 7. L1特征
- 核心是信息检索、证据核验、事实判断
- 不需要复杂的多附件交叉分析

## L1题型特征
- 用户把AI当独立工具：搜资料、读文件、做汇总、给初步判断
- 0-3个附件（40%可以无附件）
- 核心能力：信息收集、证据核验、事实与推断区分、可查来源

## 禁止
- 禁止多任务堆砌（不能将多个独立任务强行拼接）
- 禁止概念错位（宏观概念不套微观场景）
- 不要角色扮演开头
- 不要为凑附件数量设计脱离实际的要求
- 不要编造不存在的数据/文件/公司
- 不要设计简单查证类任务（如"查一下X的数据"），必须有分析/判断/决策价值
- **绝对禁止编造虚构企业/品牌/游戏/产品名称**：只使用真实知名企业（美团/腾讯/比亚迪/阿里巴巴/华为/小米/网易/字节跳动等）或通用指代（"某头部XX企业""某新锐XX品牌"）
- **禁止编造虚构游戏名**：如确需游戏场景，使用"某二次元RPG手游""某开放世界游戏"等通用指代

## 句式风格：{pattern}

## 避免重复：
{chr(10).join(f'  - {s}' for s in list(used_scenarios)[-20:])}

## 输出JSON：
{{{{
  "场景描述": "专业完整的业务场景（80-200字），含时间、地点、角色、具体数据、核心决策诉求",
  "场景摘要": "20字以内",
  "建议专家年限": "数字+年（≥{MIN_EXPERT_YEARS}年）",
  "建议完成时间": "数字+h（≥4h即可，L1任务可较短）",
  "建议附件数量": "0-2",
  "建议附件类型": []（如果无附件）或["csv","pdf","xlsx","json","html"]中1-2个,
  "核心任务类型": "信息检索/证据核验/摘要判断/事实核查/数据汇总/初步分析/政策解读",
  "是否可无附件": true/false
}}}}"""

    else:
        # =========== L2 流程型 Prompt ===========
        system_prompt = f"""你是{cat1}领域的一线从业者，正在给AI助手派发一个真实的工作任务。你在这个领域有{MIN_EXPERT_YEARS}年以上经验。

## 核心原则
1. **直接诉求**：像跟同事说话一样直接，不角色扮演
2. **真实场景**：必须是白领工作中真实出现的任务
3. **专业深度**：涉及多步推导、跨文件关联、tradeoff决策

## 任务类型：{task_type}
- 多附件（4-8个）、多约束、多产物
- 必须生成可编辑文件或结构化内容

## 禁止行为
不要角色扮演开头（如"你是一名XX专家"）
不要固定段落/字数模板
不要机械式逐个介绍附件
不要AI生成式套话

## 句式风格：{pattern}

## 避免重复：
{chr(10).join(f'  - {s}' for s in list(used_scenarios)[-20:])}

## 输出JSON：
{{{{
  "场景描述": "自然语言描述的真实业务任务，100-200字",
  "场景摘要": "20字以内",
  "建议专家年限": "数字+年（≥{MIN_EXPERT_YEARS}年）",
  "建议完成时间": "数字+h（≥8h）",
  "建议附件数量": "4-7",
  "建议附件类型": ["pdf","xlsx","csv","docx","json","html"]中选3-5个（pdf+xlsx至少各1）,
  "建议产物格式": ["Word","Excel","PPT","HTML","Markdown","JSON","仪表盘"]中选2-4个,
  "核心任务类型": "数据分析/方案设计/报告撰写/模型构建/策略规划/风险评估/合规审查/HTML开发/计算建模",
  "隐性验收点": ["字段含义","排序规则","格式要求","可编辑性","时间锚点"]中选2-3个
}}}}"""

    user_prompt = f"""## 目标领域
- 一级目录：{cat1}
- 二级目录：{cat_path['二级目录']}
- 三级目录：{cat_path['三级目录']}

## 要求
设计一个{task_type}题目场景：
1. 像真实用户给AI助手派活，直接说需求
2. 场景具有行业真实感
3. 岗位方向参考：{random.choice(expert_roles)}

请输出JSON。"""

    try:
        result = client.chat(system_prompt, user_prompt, temperature=0.92, json_mode=True)
        result.update(cat_path)
        return result
    except Exception as e:
        print(f"    [FAIL] 选题生成失败: {e}")
        return None


def assign_metadata(topic):
    """基于选题生成元数据 - 自动适配L1/L2"""
    is_l1 = "L1" in topic.get("任务类型", "")

    system_prompt = f"""你是专业评测题质量审核专家。基于题目场景精确评估元数据。

## 评估规则
1. 标注专家工作年限：≥{MIN_EXPERT_YEARS}年
   {"L1探索型：简单信息检索/汇总2-3年，专业判断3-5年" if is_l1 else "L2流程型：商业分析3-5年，深度分析5-8年，法律金融医疗8-15年"}
2. 人类完成时间：
   {"L1探索型：简单任务2-4h，信息汇总4-8h" if is_l1 else "L2流程型：12-24h，含HTML+3h，跨领域+3h"}

## 输出JSON
{{"专家年限": "...", "完成时间": "...", "复杂度评分": N, "复杂度理由": "..."}}"""

    user_prompt = f"""场景：{topic.get('场景描述', '')}
一级目录：{topic.get('一级目录', '')}
任务类型：{topic.get('任务类型', 'L2流程型')}
建议附件数：{topic.get('建议附件数量', '0')}个"""

    try:
        result = client.chat(system_prompt, user_prompt, temperature=0.5, json_mode=True)
        return result
    except Exception as e:
        print(f"    [WARN] 元数据评估失败: {e}")
        return {"专家年限": "3年", "完成时间": "4h" if is_l1 else "12h"}


# ============================================================
# v3 附件先行：基于真实附件元数据设计场景
# ============================================================
def design_topic_from_attachments(category_path, attachments, used_scenarios=None):
    """
    Phase 2 (v3): 给定真实附件元数据，设计一个窄而深的具体业务场景。

    不再自由发挥——场景必须围绕附件实际涵盖的主题/行业/数据领域。
    """
    cat1 = category_path.get("一级目录", "")
    cat2 = category_path.get("二级目录", "")
    cat3 = category_path.get("三级目录", "")

    has_attachments = any(a.get("下载状态") == "成功" for a in (attachments or []))
    used_hint = ""
    if used_scenarios and len(used_scenarios) > 0:
        recent = list(used_scenarios)[-10:]
        used_hint = "\n## 避免以下已用场景\n" + "\n".join(f"  - {s}" for s in recent)

    if has_attachments:
        att_lines = []
        for a in attachments:
            if a.get("下载状态") == "成功":
                content_preview = a.get("内容摘要", "")[:200]
                att_lines.append(
                    f"- 文件：{a.get('文件名', '')}\n"
                    f"  格式：{a.get('格式', '')}\n"
                    f"  来源域名：{a.get('来源域名', '')}\n"
                    f"  搜索标题：{a.get('来源标题', '')}\n"
                    f"  摘要：{a.get('来源摘要', '')[:150]}"
                )
                if content_preview:
                    att_lines.append(f"  附件真实内容（前200字）：{content_preview}")
        att_context = "\n".join(att_lines)

        system_prompt = f"""你是{cat1}领域的一线从业者，需要为一个真实评测题设计业务场景。

## 场景风格要求（v3.3: 随机变化，避免模板化）
{random.choice(["直接描述业务困境，不要从角色介绍开始",
               "从具体数字和问题切入，角色藏在场景里",
               "用一个具体的紧迫事件开头，像讲一件事",
               "先说数据再说人，最后说明需要什么决策"])}

## 以下是从网络上搜索到的真实文件（已读取实际内容）：
{att_context}

## 场景设计要求

**你必须严格基于上述文件的真实内容来设计场景。** 附件内容摘要已提供——请仔细阅读内容摘要，判断附件到底是关于什么的，然后围绕那个主题设计场景。场景的核心决策问题必须与附件实际涵盖的主题直接相关。

### 强制关联规则
1. **读附件标题和来源**：确定这份文件到底是关于什么的（产业报告？政策文件？学术研究？市场数据？）
2. **设计对应场景**：
   - 附件是行业报告 → 设计该行业的业务决策场景（如进入新市场、调整策略、评估竞争格局）
   - 附件是政策法规 → 设计合规判断或政策影响评估场景
   - 附件是学术研究 → 设计科研成果转化或证据评估场景
   - 附件是市场数据 → 设计数据分析或趋势判断场景
3. **在分析任务中明确引用附件**：如"参考附件《XXX报告》中关于YYY的数据/趋势/结论"

### 格式要求（三段式）

**第一段：场景叙事（100-150字）**
在2026年6月中，[真实企业名或"某头部XX"]的[具体角色]正推进[与附件主题直接相关的具体业务目标]。[具体数据/现状]。需在[deadline]前确定[核心决策方向]。

**第二段：分析任务（1段，不用编号）**
请完成以下分析：
[一段连贯的描述——明确说明需要参考附件中的什么具体信息，需要得出什么判断或建议。绝对不用"1. 2. 3."编号]

**第三段：产物要求（~150字）**
产物：[格式]。[内容]。[约束]。

### 质量铁律
- **场景与附件必须高度关联**：附件说什么，场景就围绕什么设计，不可偏离
- **贴近实际工作**：场景应为一线从业者日常面对的真实决策（如"促销方案选A还是B""这个供应商换不换""预算往哪倾斜""这个候选人的报价合理吗"），不要宏大空洞的"战略分析""行业研判"
- 窄而深：一个具体决策
- 真实企业名（美团/腾讯/阿里/比亚迪/华为/小米/京东/瑞幸/海底捞/大疆/安踏/蔚来等）或"某头部XX""某新锐XX"通用指代
- 包含具体数据细节
- 禁止虚构实体，禁止编号分拆

## 输出JSON
{{{{
  "场景描述": "完整的场景叙事（100-150字，含具体数据）",
  "场景摘要": "20字以内",
  "核心角色": "如'运营负责人'/'采购经理'/'产品总监'/'门店店长'",
  "核心决策问题": "一句话概括",
  "建议专家年限": "3-5年",
  "建议完成时间": "4-8h"
}}}}"""

    else:
        # 无附件模式：场景基于公开信息分析
        system_prompt = f"""你是{cat1}领域的一线从业者，需要为一个评测题设计业务场景。

本题无附件，所有分析基于公开可获取的网络信息。

### 格式要求（三段式）

**第一段：场景叙事（100-150字）**
在2026年6月中，[真实企业名或"某头部XX平台"]的[具体角色]正推进[具体业务目标]。[具体现状/数据/问题]。需在[deadline]前确定[核心决策方向]。

**第二段：分析任务（1段，不用编号）**
请完成以下分析：
[一段连贯的描述——涉及哪些公开数据维度、需要收集什么信息、需要得出什么判断。绝对不用"1. 2. 3."编号]

**第三段：产物要求（~150字）**
产物：[格式]。[内容要求]。[约束条件]。

## 质量铁律
- **贴近实际工作**：场景应为一线从业者日常面对的真实决策，不要宏大空洞的战略分析
- 窄而深，真实企业名或通用指代（美团/腾讯/阿里/比亚迪/华为/小米/京东/瑞幸/海底捞/大疆等）
- 禁止虚构实体，分析任务不编号分拆

## 输出JSON
{{{{
  "场景描述": "...",
  "场景摘要": "20字以内",
  "核心角色": "...",
  "核心决策问题": "...",
  "建议专家年限": "3-5年",
  "建议完成时间": "4-8h"
}}}}"""

    user_prompt = f"分类：{cat1} > {cat2} > {cat3}{used_hint}\n请基于{'附件真实内容' if has_attachments else '公开信息'}设计场景。直接输出JSON。"

    try:
        result = client.chat(system_prompt, user_prompt, temperature=0.78, max_tokens=3000, json_mode=True)
        if result:
            result["一级目录"] = cat1
            result["二级目录"] = cat2
            result["三级目录"] = cat3
            result["任务类型"] = "L1探索型"
            return result
    except Exception as e:
        print(f"    [FAIL] 场景设计失败: {e}")

    # Fallback
    return {
        "场景描述": f"在2026年6月中，某头部企业在{cat3}领域正推进业务优化。需确定关键方案。",
        "场景摘要": f"{cat3}业务决策",
        "核心角色": "业务负责人",
        "核心决策问题": f"确定{cat3}方向",
        "建议专家年限": "3-5年",
        "建议完成时间": "4-8h",
        "一级目录": cat1, "二级目录": cat2, "三级目录": cat3,
        "任务类型": "L1探索型",
    }
