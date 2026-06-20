"""
L2质量检查、步骤、checklist、产物、附件守卫的单元测试
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_l2_quality_hard_fail_empty_product():
    """产物格式为空 → 硬失败"""
    from backend.generation.l2_quality_checker import check_l2_quality

    question = {
        "题目": "请帮我写一份投资分析报告",
        "做题关键步骤": "1. 阅读附件\n2. 提取数据\n3. 建立框架\n4. 完成分析\n5. 生成报告\n6. 核验数据\n7. 标注缺口\n8. 完成交付\n9. 自检格式",
        "打分checklist": "是否完成主流程\n是否使用附件\n是否核验关键事实\n是否识别冲突\n是否完成产物\n是否可编辑\n是否区分事实推断\n是否防编造\n是否给出结论",
        "产物格式标签": "",
        "产物内容（总结概括）": "详细的分析报告",
        "相关附件": "a.pdf, b.xlsx, c.json, d.html",
    }
    passed, hard, warns = check_l2_quality(question)
    assert not passed, f"产物格式为空应该不通过，hard={hard}"


def test_l2_quality_hard_fail_few_attachments():
    """附件少于4个 → 硬失败"""
    from backend.generation.l2_quality_checker import check_l2_quality

    question = {
        "题目": "分析市场趋势",
        "做题关键步骤": "1. 阅读材料\n2. 提取数据\n3. 建立框架\n4. 完成分析\n5. 生成产物\n6. 核验\n7. 标注缺口\n8. 自检交付",
        "打分checklist": "是否完成主流程\n是否使用附件\n是否核验\n是否识别冲突\n是否完成产物\n是否可编辑\n是否区分事实\n是否防编造\n是否给出结论",
        "产物格式标签": "DOCX/Word",
        "产物内容（总结概括）": "市场分析报告，含结构化章节和证据引用",
        "相关附件": "a.pdf",  # 只有1个
    }
    passed, hard, warns = check_l2_quality(question)
    assert not passed, "附件少于4个应该不通过"


def test_l2_quality_hard_fail_few_steps():
    """步骤少于8条 → 硬失败"""
    from backend.generation.l2_quality_checker import check_l2_quality

    question = {
        "题目": "分析市场",
        "做题关键步骤": "1. 阅读\n2. 分析\n3. 输出",
        "打分checklist": "是否完成\n是否使用材料\n是否防编造\n是否核验\n是否区分事实\n是否可交付\n是否给出结论\n是否自检",
        "产物格式标签": "DOCX/Word",
        "产物内容（总结概括）": "市场分析报告，含章节、表格、证据",
        "相关附件": "a.pdf, b.xlsx, c.json, d.html",
    }
    passed, hard, warns = check_l2_quality(question)
    assert not passed, f"步骤少于8条应该不通过，实际{passed}"


def test_l2_quality_pass_normal():
    """正常L2题目应该通过质量检查"""
    from backend.generation.l2_quality_checker import check_l2_quality

    question = {
        "题目": "手头有4份关于某消费品牌的市场材料，需要整合成可交付的投资分析报告",
        "题目领域一级目录": "投资战略、专业服务与企业经营",
        "题目领域二级目录": "投资研究与尽调判断",
        "题目领域三级目录": "品牌消费赛道投资尽调",
        "做题关键步骤": "\n".join([
            "1. 识别主流程和交付目标",
            "2. 从行业报告中提取赛道规模、竞争格局和增长趋势，形成行业概览",
            "3. 从竞品数据中提取市场份额、财务指标和经营策略，完成竞品对标",
            "4. 从审计报告中提取关键财务数据和风险披露，完成财务分析",
            "5. 统一各附件之间的数据口径，识别信息冲突或缺口",
            "6. 建立估值模型，完成情景分析和风险清单",
            "7. 生成DOCX格式投资分析报告，含行业概览、竞品对标、财务分析、估值测算和投资建议",
            "8. 对报告进行结构、证据、计算和格式自检",
            "9. 标注不确定假设和待人工复核事项",
        ]),
        "打分checklist": "\n".join([
            "是否完成品牌消费赛道的行业概览，包含赛道规模、竞争格局和增长趋势的具体数据",
            "是否正确使用竞品数据完成对标分析，关键指标有来源标注",
            "是否完成财务分析并识别了关键风险披露事项",
            "是否完成估值测算且包含情景分析，假设条件清晰",
            "是否识别了附件之间的数据口径冲突或信息缺口",
            "是否生成可编辑的DOCX格式报告，章节结构完整",
            "是否区分事实、推断和不确定信息，不确定内容已单独标注",
            "是否避免编造不存在的数据、链接或企业信息",
            "是否给出了明确的投资建议，且有附件或公开数据支撑",
            "是否对报告进行了结构、证据和格式自检",
        ]),
        "产物格式标签": "DOCX/Word",
        "产物内容（总结概括）": "投资分析报告，含行业概览、竞品对标、财务分析、风险清单、估值测算和投资建议等章节，所有数据标注来源，包含结构化章节、核心表格和风险边界说明",
        "相关附件": "行业报告.pdf, 竞品数据.xlsx, 审计报告.pdf, 市场数据.json",
    }
    passed, hard, warns = check_l2_quality(question)
    assert passed, f"正常L2题目应该通过，hard_fails={hard}"


def test_l2_process_guard():
    """流程守卫：检查材料→分析→产物→自检链条"""
    from backend.guards.l2_process_guard import check_l2_process

    good_q = {
        "题目": "整合4份材料成投资报告",
        "做题关键步骤": "\n".join([
            "1. 梳理附件资料的类型和用途",
            "2. 提取各附件中的关键数据和条款",
            "3. 对比分析各来源的数据口径差异",
            "4. 建立估值模型",
            "5. 完成情景分析和风险判断",
            "6. 生成DOCX格式投资备忘录",
            "7. 对产物结构和数据进行自检",
            "8. 标注不确定假设和待人工复核事项",
        ]),
    }
    passed, issues = check_l2_process(good_q)
    assert passed, f"正常流程应通过，issues={issues}"


def test_l2_product_guard():
    """产物守卫：非空+可编辑+内容具体"""
    from backend.guards.l2_product_guard import check_l2_product

    good_q = {
        "产物格式标签": "DOCX/Word",
        "产物内容（总结概括）": "投资备忘录，包含行业分析、财务测算、风险评估、投资建议等章节，所有数据标注来源，产物可编辑可交付",
    }
    passed, issues = check_l2_product(good_q)
    assert passed, f"正常产物应通过，issues={issues}"

    bad_q = {
        "产物格式标签": "",
        "产物内容（总结概括）": "",
    }
    passed2, issues2 = check_l2_product(bad_q)
    assert not passed2, "空产物应不通过"


def test_l2_attachment_guard_count():
    """附件守卫：数量检查"""
    from backend.guards.l2_attachment_guard import check_l2_attachments

    # 少于4个
    few = [{"文件名": "a.pdf", "下载状态": "成功"}]
    passed, issues = check_l2_attachments({}, few, [])
    assert not passed, f"少于4个附件应不通过，issues={issues}"

    # 合格
    ok = [
        {"文件名": "a.pdf", "下载状态": "成功", "main_topics": ["政策"]},
        {"文件名": "b.xlsx", "下载状态": "成功", "main_topics": ["数据"]},
        {"文件名": "c.json", "下载状态": "成功", "main_topics": ["案例"]},
        {"文件名": "d.html", "下载状态": "成功", "main_topics": ["行业报告"]},
        {"文件名": "e.pdf", "下载状态": "成功", "main_topics": ["标准"]},
    ]
    passed2, issues2 = check_l2_attachments({}, ok, [])
    # 5个附件应该通过（警告可以存在，但不应该有HARD失败）
    hard_only = [i for i in issues2 if "[HARD]" in i]
    assert len(hard_only) == 0, f"5个合格附件应无HARD失败，issues={hard_only}"
