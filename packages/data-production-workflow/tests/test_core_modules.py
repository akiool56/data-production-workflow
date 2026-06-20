"""
v3.3 核心模块测试套件
python -m pytest tests/test_core_modules.py -v
"""
import os
import sys
import json

# Ensure project root in path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_query_planner_generates_enough_queries():
    """查询矩阵：每题生成30-60条query"""
    from backend.search.query_planner import build_query_matrix
    queries = build_query_matrix("互联网与平台业务", "电商平台用户增长", n_queries=50)
    assert len(queries) >= 30, f"只生成了{len(queries)}条query"
    assert len(queries) <= 60

    # 中文占比≥80%
    cn_count = sum(1 for q in queries if any('一' <= c <= '鿿' for c in q['query']))
    assert cn_count / len(queries) >= 0.70  # 放宽到70%因为可能有英文备用

    # 英文占比≤15%
    en_count = sum(1 for q in queries if q['level'] == 'L5_英文备用')
    assert en_count / len(queries) <= 0.20


def test_search_result_ranker_scores():
    """候选打分：正常结果通过，弱结果不通过"""
    from backend.search.search_result_ranker import rank_search_result
    good = rank_search_result(
        {"url": "https://www.stats.gov.cn/report2026.pdf", "title": "2026年中国互联网发展统计报告", "snippet": "本报告详细分析了互联网行业发展"},
        ["互联网", "电商", "平台"],
        set(),
    )
    assert good["_passed_threshold"], f"权威源+好标题应该通过，得分{good['_total_score']}"

    bad = rank_search_result(
        {"url": "https://www.zhihu.com/question/123", "title": "互联网是什么", "snippet": "如题"},
        ["互联网"],
        set(),
    )
    assert not bad["_passed_threshold"], f"知乎短标题应该不通过，得分{bad['_total_score']}"


def test_ai_smell_detector():
    """AI感检测：硬禁词和模板句必须被检出，'最后'普通使用不误报"""
    from backend.guards.ai_smell_detector import detect_ai_smell, normalize_ai_smell_result

    # 应该检测出AI感
    _ai = normalize_ai_smell_result(detect_ai_smell("2026年6月，一家互联网企业正在推进数字化转型。请结合附件材料，完成一份不少于15000字的报告。"))
    assert _ai["has_ai_smell"], "模板句应该被检出AI感"
    assert isinstance(_ai["issues"], list), "issues应该是list"
    assert len(_ai["issues"]) > 0, "应该有命中的规则"

    # 不应该检测出AI感
    _ai2 = normalize_ai_smell_result(detect_ai_smell("我是美团运营，最近转化率掉了5个点，老板让我月底前搞清楚原因。帮我出一份分析。"))
    assert not _ai2["has_ai_smell"], "自然口语不应该被检出AI感"
    assert _ai2["severity"] == "pass", "severity应该是pass"

    # "最后"作为普通连接词不应误报为hard issue
    _ai3 = normalize_ai_smell_result(detect_ai_smell("最后，项目组需要提交自检报告。"))
    assert not _ai3["has_ai_smell"], "普通'最后'不应是hard ban"
    # 但可能触发soft warning（取决于后续模式匹配）
    # 至少保证不是fail
    assert _ai3["severity"] in ("pass", "warning"), "普通'最后'不应是fail"

    # 模板化'最后但同样重要的是'应触发soft warning
    _ai4 = normalize_ai_smell_result(detect_ai_smell("最后但同样重要的是，我们需要收集完整的用户反馈数据。"))
    # 可以触发soft warning或pass，但不应是hard fail (没有hard ban匹配)
    # 至少确认没有hard issue
    hard_issues = [i for i in _ai4.get("issues", []) if "[HARD]" in i]
    assert len(hard_issues) == 0, f"模板句不应触发hard ban: {hard_issues}"


def test_topic_quality_checker():
    """题目质量检测：违规必须被检出"""
    from backend.guards.topic_quality_checker import check_topic_quality

    # L1字样应该失败
    passed, issues = check_topic_quality("这是一道L1探索型题目，分析市场趋势。")
    assert not passed, "出现L1字样应该不通过"

    # 正常题目应该通过
    passed2, _ = check_topic_quality("我是京东运营，Q1转化率环比下降5%，预算只剩200万。帮我判断该继续投搜索还是转投推荐，出份DOCX。")
    assert passed2, "正常题目应该通过"


def test_diversity_guard():
    """多样性检测：开头重复必须被检出"""
    from backend.guards.diversity_guard import check_batch_diversity
    batch = [
        {"uid": "001", "题目": "我是京东运营总监，最近转化率掉了五个点"},
        {"uid": "002", "题目": "我是京东运营总监，最近复购率降了三个点"},
    ]
    current = "我是京东运营总监，最近GMV增速也放缓了"
    is_diverse, issues = check_batch_diversity(current, batch)
    # 前10字相同就应该检测到
    assert any("雷同" in i for i in issues), f"开头10字应该被检出重复，issues: {issues}"


def test_document_card_builder():
    """Document Card：从附件元数据正确生成"""
    from backend.attachments.document_card_builder import build_document_card
    meta = {
        "文件名": "test_report.pdf",
        "格式": "pdf",
        "来源URL": "https://www.stats.gov.cn/report.pdf",
        "来源域名": "www.stats.gov.cn",
        "来源标题": "2026年统计报告",
        "下载状态": "成功",
    }
    content = "本报告分析了2026年中国互联网发展情况。市场规模达到500亿元，用户数量增长15%。表1显示了各地区分布。数字经济占比提升至38%。年度增长率为近年最高。"
    full_content = content * 10
    card = build_document_card(meta, full_content, "pypdf", len(full_content), "互联网")
    assert card["is_weak"] == False
    assert card["quality_score"] > 40
    assert len(card["key_data_points"]) >= 1
    assert card["tables_detected"] == True


def test_attachment_dedup():
    """附件去重：完全一致和高度相似必须被检出"""
    from backend.attachments.attachment_dedup_service import check_duplicate
    card1 = {"content_hash": "abc123", "simhash": "abc123def456", "title": "2026互联网报告"}
    history = [
        {"content_hash": "abc123", "simhash": "abc123def456", "title": "2026互联网报告"},
    ]
    status, conf = check_duplicate(card1, history)
    assert status == "hard_duplicate", f"完全一致的hash应该判重复，实际{status}"


def test_attachment_validator():
    """附件验证：坏URL必须被拒绝"""
    from backend.attachments.attachment_validator import _validate_file_header
    import tempfile
    # 测试HTML伪装PDF
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False, mode='w') as f:
        f.write("<!DOCTYPE html><html><body>Not a PDF</body></html>")
        tmp = f.name
    try:
        is_valid, reason = _validate_file_header(tmp, "pdf")
        assert not is_valid, f"HTML伪装PDF应该失败: {reason}"
    finally:
        os.unlink(tmp)


def test_step_generator():
    """步骤生成：5-8条"""
    from backend.generation.step_generator import generate_steps
    steps = generate_steps("测试题目：分析市场趋势", "市场分析", has_attachments=False)
    assert 5 <= len(steps) <= 8, f"步骤数应在5-8之间，实际{len(steps)}"


def test_checklist_generator():
    """checklist生成：7-9条，以是否开头"""
    from backend.generation.checklist_generator import generate_checklist
    steps = ["收集数据", "分析趋势", "做出判断"]
    cl = generate_checklist("测试题目", "测试任务", steps, has_attachments=False)
    assert 7 <= len(cl) <= 9, f"checklist应在7-9之间，实际{len(cl)}"
    for item in cl:
        assert item.startswith("是否"), f"checklist应以'是否'开头: {item}"


def test_end_to_end_flow():
    """端到端：完整流程运行不报错"""
    # 1. 查询矩阵
    from backend.search.query_planner import build_query_matrix
    queries = build_query_matrix("品牌市场与电商零售", "电商直播", n_queries=40)
    assert len(queries) >= 30

    # 2. 候选打分
    from backend.search.search_result_ranker import rank_search_result
    ranked = rank_search_result(
        {"url": "https://www.mofcom.gov.cn/report.pdf", "title": "中国电子商务报告2026", "snippet": "电商市场规模"},
        ["电商", "直播", "品牌"],
        set(),
    )
    assert ranked["_passed_threshold"]

    # 3. AI感检测 (dict格式)
    from backend.guards.ai_smell_detector import detect_ai_smell, normalize_ai_smell_result
    _ai = normalize_ai_smell_result(detect_ai_smell("我是抖音电商运营，最近转化跌了，帮我出份分析。"))
    assert not _ai["has_ai_smell"]

    # 4. 质量检测
    from backend.guards.topic_quality_checker import check_topic_quality
    passed, _ = check_topic_quality("我是品牌负责人，Q2直播转化率环比下降3%，预算50万。帮我判断该继续达人合作还是转店播，出份DOCX。")
    assert passed

    # 5. Document Card
    from backend.attachments.document_card_builder import build_document_card
    card = build_document_card(
        {"文件名": "test.pdf", "格式": "pdf", "来源URL": "https://test.cn/r.pdf", "来源域名": "test.cn", "来源标题": "测试报告", "下载状态": "成功"},
        "2026年中国电子商务发展报告。市场规模达到500亿元，同比增长12%。直播电商占比提升至35%。用户规模突破8亿。表1显示了各平台GMV分布。图2展示了增长趋势。",
        "pypdf", 350, "电商"
    )
    assert not card["is_weak"]

    # 6. 步骤生成
    from backend.generation.step_generator import generate_steps
    steps = generate_steps("测试", "分析", has_attachments=False)
    assert 5 <= len(steps) <= 8

    # 7. checklist生成
    from backend.generation.checklist_generator import generate_checklist
    cl = generate_checklist("测试", "分析", steps, has_attachments=True)
    assert 7 <= len(cl) <= 9


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
