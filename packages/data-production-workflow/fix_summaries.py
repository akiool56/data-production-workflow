"""
修复10题的"任务概括"字段 — 使用LLM生成真正的概括，不再是截断文本
"""
import json
import os
import sys

# 加入项目根目录
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from llm_client import DeepSeekClient

JSON_PATH = "C:/Users/31085/Desktop/数据生产工作流/output/L2批次_0617/L2批次_0617_完整数据.json"

def generate_summary(topic_text: str, cat3: str, client) -> str:
    """用LLM生成20-30字的核心任务概括"""
    prompt = f"""阅读以下L2流程型题目的题面，用一句话概括核心任务（20-30字）。
要求：
- 不要复述背景细节，直接概括"要做什么"
- 不要出现"基于XX材料""结合XX报告"这类表述
- 语言精炼，像"为某SaaS公司诊断签约增长但留存率下滑的原因并提出留存优化方案"这样

题面：{topic_text[:800]}

直接输出概括（20-30字）："""
    try:
        result = client.chat("你是题目概括专家，擅长用一句话精准概括核心任务。", prompt, temperature=0.3, max_tokens=100)
        summary = str(result).strip().rstrip("。，；")
        # 去掉可能的引号
        summary = summary.strip("\"'「」")
        if 8 <= len(summary) <= 120:
            return summary
        else:
            print(f"    [WARN] 概括长度异常({len(summary)}字): {summary}")
            return ""
    except Exception as e:
        print(f"    [ERROR] LLM调用失败: {e}")
        return ""

# 加载数据
with open(JSON_PATH, 'r', encoding='utf-8') as f:
    data = json.load(f)

questions = data if isinstance(data, list) else data.get('questions', [])
print(f"加载 {len(questions)} 题")

client = DeepSeekClient()

for i, q in enumerate(questions):
    topic = q.get("题目", "")
    cat3 = q.get("题目领域三级目录", "")
    old_summary = q.get("任务概括", "")
    uid = q.get("uid", "")

    print(f"\n[{i+1}/{len(questions)}] {uid}")
    print(f"  旧概括: {old_summary[:60]}...")

    new_summary = generate_summary(topic, cat3, client)

    if new_summary:
        q["任务概括"] = new_summary
        print(f"  新概括: {new_summary}")
    else:
        # fallback: 从题目提取第一句完整句子
        sentences = topic.replace("。", ".").split(".")
        for s in sentences:
            s = s.strip()
            if len(s) > 15 and len(s) < 100:
                q["任务概括"] = s[:80]
                print(f"  新概括(fallback): {s[:80]}")
                break
        else:
            q["任务概括"] = cat3
            print(f"  新概括(fallback-cat3): {cat3}")

# 保存
with open(JSON_PATH, 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"\n✅ 已更新 {len(questions)} 题的任务概括，保存到 {JSON_PATH}")
