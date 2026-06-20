"""
从更新后的JSON重新生成CSV和批次汇总
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from output_formatter import generate_feishu_csv, generate_batch_summary

BATCH_DIR = "C:/Users/31085/Desktop/数据生产工作流/output/L2批次_0617"
JSON_PATH = os.path.join(BATCH_DIR, "L2批次_0617_完整数据.json")
BATCH_NAME = "L2批次_0617"

with open(JSON_PATH, 'r', encoding='utf-8') as f:
    data = json.load(f)

questions = data if isinstance(data, list) else data.get('questions', [])
print(f"加载 {len(questions)} 题")

# 重新生成CSV
csv_path = os.path.join(BATCH_DIR, f"{BATCH_NAME}_飞书导入.csv")
generate_feishu_csv(questions, csv_path)
print(f"CSV已更新: {csv_path}")

# 重新生成批次汇总
summary_path = os.path.join(BATCH_DIR, f"{BATCH_NAME}_批次汇总.md")
generate_batch_summary(questions, BATCH_NAME)
print(f"汇总已更新: {summary_path}")

print("✅ 所有输出文件已更新")
