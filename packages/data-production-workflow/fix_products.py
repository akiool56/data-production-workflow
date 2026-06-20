"""
用LLM重新生成10题差异化的产物内容描述
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm_client import DeepSeekClient

JSON_PATH = "C:/Users/31085/Desktop/数据生产工作流/output/L2批次_0617/L2批次_0617_完整数据.json"

with open(JSON_PATH, 'r', encoding='utf-8') as f:
    data = json.load(f)

questions = data if isinstance(data, list) else data.get('questions', [])
print(f"加载 {len(questions)} 题")

client = DeepSeekClient()

# 格式轮换池
ALL_FORMATS = ["DOCX/Word", "XLSX/Excel", "HTML/看板", "PPTX/演示", "Markdown/简报", "JSON/数据"]

# 已用格式跟踪
used_formats = []

for i, q in enumerate(questions):
    uid = q.get("uid", "")
    topic = q.get("题目", "")
    cat1 = q.get("题目领域一级目录", "")
    cat3 = q.get("题目领域三级目录", "")
    steps = q.get("做题关键步骤", "")
    old_fmt = q.get("产物格式标签", "")
    old_content = q.get("产物内容（总结概括）", "")

    # 基于UID决定格式（轮换）
    uid_num = int(str(uid).split("_")[-1]) if uid else 0
    fmt_index = uid_num % len(ALL_FORMATS)
    base_format = ALL_FORMATS[fmt_index]

    # 格式回避（同格式不超过2次）
    if used_formats.count(base_format) >= 2:
        available = [f for f in ALL_FORMATS if used_formats.count(f) < 2]
        if available:
            base_format = available[uid_num % len(available)]
        else:
            base_format = ALL_FORMATS[(fmt_index + 1) % len(ALL_FORMATS)]

    used_formats.append(base_format)

    print(f"\n[{i+1}] {uid} | {base_format}")
    print(f"  旧: {old_content[:40]}...")

    # LLM生成差异化产物描述
    prompt = f"""你是一个行业解决方案架构师。根据以下L2任务的题面，用2-3句话（60-100字）描述这个任务需要产出的具体交付物。

规则：
- 不要套用通用模板，必须针对具体任务
- 写清楚"要产出什么格式的什么文件，包含哪些具体章节/表格/模块"
- 将格式({base_format})自然融入描述中

题面（前400字）：{topic[:400]}

输出示例格式（只参考结构，不要照抄文字）：
"Word格式的跨境电商合规风险排查报告，需包含法规适用性矩阵、企业自评清单和整改优先级排序表"
"Excel格式的某SaaS公司客户留存分析测算模型，需包含同期群留存表、流失原因分类统计和干预方案ROI测算"
"HTML交互式看板，展示某城市营商环境指标对比，需包含区级排名筛选、指标趋势图和异常值标注"

直接输出产物描述（60-100字）："""

    try:
        result = client.chat("你是行业解决方案架构师。", prompt, temperature=0.7, max_tokens=200)
        new_content = str(result).strip().rstrip("。，；")
        if 15 <= len(new_content) <= 200:
            q["产物内容（总结概括）"] = new_content + "。"  # 加句号结尾
            q["产物格式标签"] = base_format
            print(f"  新: {new_content}")
        else:
            print(f"  [WARN] LLM返回长度异常({len(new_content)}): {new_content[:50]}")
            # 保留原内容但更新格式
            q["产物格式标签"] = base_format
    except Exception as e:
        print(f"  [ERROR] {e}")

# 保存
with open(JSON_PATH, 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"\n✅ 产物内容已更新，保存到 {JSON_PATH}")

# 打印最终的格式分布
fmt_dist = {}
for q in (data if isinstance(data, list) else data.get('questions', [])):
    f = q.get("产物格式标签", "")
    fmt_dist[f] = fmt_dist.get(f, 0) + 1
print(f"\n格式分布: {fmt_dist}")
