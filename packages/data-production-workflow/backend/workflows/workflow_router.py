"""
v3.3 Workflow Router — 根据mode参数路由到L1或L2工作流
"""
import os
from typing import Dict, Optional


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def get_workflow_profile(mode: str = "auto") -> str:
    """
    解析mode参数，返回实际使用的profile名称。
    mode: 'l1' | 'l2' | 'auto'
    """
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    profiles_config = load_yaml_config(os.path.join(BASE, "config", "workflow_profiles.yaml"))

    router_rules = profiles_config.get("router_rules", {})
    default_mode = router_rules.get("default_mode", "l2")

    if mode == "auto":
        return default_mode
    elif mode in ("l1", "l2"):
        return mode
    else:
        return default_mode


def is_l1_mode(mode: str) -> bool:
    return get_workflow_profile(mode) == "l1"


def is_l2_mode(mode: str) -> bool:
    return get_workflow_profile(mode) == "l2"


def get_profile_config(profile_name: str) -> dict:
    """获取指定profile的配置"""
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    profiles_config = load_yaml_config(os.path.join(BASE, "config", "workflow_profiles.yaml"))
    return profiles_config.get("profiles", {}).get(profile_name, {})


def get_l1_config() -> dict:
    """获取L1 profile完整配置"""
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return load_yaml_config(os.path.join(BASE, "config", "l1_profile.yaml"))


def get_l2_config() -> dict:
    """获取L2 profile完整配置"""
    BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return load_yaml_config(os.path.join(BASE, "config", "l2_profile.yaml"))


def verify_l1_isolation() -> bool:
    """
    验证L1配置文件未被L2改动污染。
    检查关键字段值是否仍在L1范围内。
    """
    l1_config = get_l1_config()
    l1_rules = l1_config.get("l1_rules", {})

    checks = [
        l1_rules.get("steps", {}).get("min") == 5,
        l1_rules.get("steps", {}).get("max") == 8,
        l1_rules.get("checklist", {}).get("min") == 7,
        l1_rules.get("checklist", {}).get("max") == 9,
        l1_rules.get("attachment", {}).get("min") == 0,
        l1_rules.get("attachment", {}).get("max") == 3,
        l1_rules.get("topic", {}).get("max_chars") == 500,
        l1_rules.get("human_time", {}).get("min_hours") == 4,
    ]
    return all(checks)
