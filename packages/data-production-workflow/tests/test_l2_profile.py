"""
L2 Profile隔离测试 — 验证L1/L2配置独立，规则不互相污染
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_yaml(path):
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_l1_config_unchanged():
    """L2配置不能覆盖L1配置 — L1规则值保持不变"""
    l1 = load_yaml(os.path.join(BASE, "config", "l1_profile.yaml"))
    l1_rules = l1.get("l1_rules", {})

    assert l1_rules.get("steps", {}).get("min") == 5, "L1步骤min应为5"
    assert l1_rules.get("steps", {}).get("max") == 8, "L1步骤max应为8"
    assert l1_rules.get("checklist", {}).get("min") == 7, "L1 checklist min应为7"
    assert l1_rules.get("checklist", {}).get("max") == 9, "L1 checklist max应为9"
    assert l1_rules.get("attachment", {}).get("min") == 0, "L1附件min应为0"
    assert l1_rules.get("attachment", {}).get("max") == 3, "L1附件max应为3"
    assert l1_rules.get("topic", {}).get("max_chars") == 500
    assert l1_rules.get("human_time", {}).get("min_hours") == 4


def test_l2_config_isolated():
    """L2配置存在且与L1不同"""
    l2 = load_yaml(os.path.join(BASE, "config", "l2_profile.yaml"))
    l2_def = l2.get("l2_definition", {})

    assert l2_def.get("name") == "L2流程型"
    assert l2_def.get("task_type_field") == "L2流程型"

    l2_vs = l2.get("l2_vs_l1", {})
    l2_rules = l2_vs.get("l2", {})
    assert l2_rules.get("attachment_count") == "4-8"
    assert l2_rules.get("steps") == "8-15"
    assert l2_rules.get("checklist") == "7-10"

    # 隔离规则存在
    iso = l2.get("isolation_rules", [])
    assert len(iso) >= 4


def test_workflow_router_default():
    """默认mode为l2"""
    from backend.workflows.workflow_router import get_workflow_profile
    assert get_workflow_profile("auto") == "l2"
    assert get_workflow_profile("l2") == "l2"
    assert get_workflow_profile("l1") == "l1"


def test_l1_isolation_verification():
    """verify_l1_isolation通过"""
    from backend.workflows.workflow_router import verify_l1_isolation
    assert verify_l1_isolation() is True


def test_l2_step_rules():
    """L2步骤规则: 8-15条"""
    rules = load_yaml(os.path.join(BASE, "config", "l2_step_rules.yaml"))
    l2sr = rules.get("l2_step_rules", {})
    assert l2sr.get("min_count") == 8
    assert l2sr.get("max_count") == 15
    required = l2sr.get("required_flow", [])
    assert len(required) >= 8


def test_l2_checklist_rules():
    """L2 checklist规则: 7-10条，以'是否'开头"""
    rules = load_yaml(os.path.join(BASE, "config", "l2_checklist_rules.yaml"))
    l2cr = rules.get("l2_checklist_rules", {})
    assert l2cr.get("min_count") == 7
    assert l2cr.get("max_count") == 10
    assert l2cr.get("all_start_with") == "是否"


def test_l2_attachment_rules():
    """L2附件规则: 4-8个"""
    rules = load_yaml(os.path.join(BASE, "config", "l2_attachment_rules.yaml"))
    l2ar = rules.get("l2_attachment_rules", {})
    target = l2ar.get("target_count", {})
    assert target.get("min") == 4
    assert target.get("max") == 8


def test_l2_product_rules():
    """L2产物规则: 必填"""
    rules = load_yaml(os.path.join(BASE, "config", "l2_product_rules.yaml"))
    l2pr = rules.get("l2_product_rules", {})
    assert l2pr.get("product_required") is True
    assert l2pr.get("editable_first") is True
    must_include = l2pr.get("product_description_must_include", [])
    assert len(must_include) >= 4


def test_l2_style_rules():
    """L2风格规则: 禁止情绪渲染"""
    rules = load_yaml(os.path.join(BASE, "config", "l2_style_rules.yaml"))
    style = rules.get("l2_topic_style", {})
    forbidden_emo = style.get("forbidden_emotional", [])
    assert "焦头烂额" in forbidden_emo
    assert "心里没底" in forbidden_emo
    forbidden_tmpl = style.get("forbidden_templates", [])
    assert len(forbidden_tmpl) >= 8


def test_l2_quality_rules():
    """L2质量规则: 含关键硬失败条件"""
    rules = load_yaml(os.path.join(BASE, "config", "l2_quality_rules.yaml"))
    l2qr = rules.get("l2_quality_rules", {})
    hard_fail = l2qr.get("hard_fail", [])
    # 关键硬失败必须存在
    hard_fail_text = " ".join(hard_fail)
    assert "产物格式字段为空" in hard_fail_text
    assert "附件少于4个" in hard_fail_text
    assert "步骤少于8条" in hard_fail_text
