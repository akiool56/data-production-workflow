"""
输出格式化模块（重建版）
- 规范文件夹命名（使用目录+编号，不再截取题目文本）
- 生成飞书导入CSV
- 支持飞书API直写
"""
import os
import csv
import json
import shutil
from datetime import datetime
from config import OUTPUT_DIR, OUTPUT_FIELDS


def make_folder_name(question):
    """
    生成规范文件夹名：{三级目录简称}_{编号}
    如：债券信用评级与违约预警_001
    """
    uid = question.get("uid", "unknown")
    cat3 = question.get("题目领域三级目录", "未分类")

    # 用三级目录作为文件夹名（取前40字符）
    short_cat = cat3.replace("/", "-").replace("\\", "-").replace(":", "-").strip()
    if len(short_cat) > 40:
        short_cat = short_cat[:40]

    return f"{short_cat}_{uid}"


def save_question_to_folder(question, attachments, batch_name):
    """
    为每道题创建规范文件夹：
    {batch_name}/
      {三级目录}_{uid}/
        题目信息.md
        题目数据.json
        {batch_name}_飞书导入.csv  ← 每个文件夹里也放一份
        attachments/
          逼真文件1.csv
          逼真文件2.pdf
          ...
    """
    uid = question.get("uid", "unknown")
    folder_name = make_folder_name(question)
    batch_dir = os.path.join(OUTPUT_DIR, batch_name)
    folder_path = os.path.join(batch_dir, folder_name)
    attachments_subdir = os.path.join(folder_path, "attachments")
    os.makedirs(attachments_subdir, exist_ok=True)

    # 1. 保存题目信息为Markdown
    md_path = os.path.join(folder_path, "题目信息.md")
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(f"# {uid}: {question.get('题目领域三级目录', '')}\n\n")
        f.write(f"## 题目\n\n{question.get('题目', '')}\n\n")
        f.write(f"---\n## 字段信息\n\n")
        f.write(f"| 字段 | 值 |\n|------|------|\n")
        for key in OUTPUT_FIELDS:
            val = str(question.get(key, "")).replace("\n", "<br>")[:200]
            f.write(f"| {key} | {val} |\n")
        f.write(f"\n---\n## 附件清单\n\n")
        for att in attachments:
            f.write(f"- **{att.get('文件名', '')}** ({att.get('格式', '')}): {att.get('内容描述', '')}\n")

    # 2. 保存结构化数据
    json_path = os.path.join(folder_path, "题目数据.json")
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(question, f, ensure_ascii=False, indent=2)

    # 3. 复制附件（保留完整元数据）
    copied_files = []
    for att in attachments:
        src = att.get("路径", "")
        new_meta = dict(att)  # 保留所有元数据（来源域名/URL/标题/摘要等）
        if src and os.path.exists(src):
            dst_name = att.get("文件名", os.path.basename(src))
            dst = os.path.join(attachments_subdir, dst_name)
            try:
                shutil.copy2(src, dst)
                new_meta["路径"] = dst
            except Exception as e:
                print(f"    [WARN] 复制附件失败 {dst_name}: {e}")
        copied_files.append(new_meta)

    question["_附件详情"] = copied_files
    question["_文件夹路径"] = folder_path

    print(f"  [FOLDER] {folder_name}/")
    return folder_path, copied_files


def generate_feishu_csv(questions, output_path):
    """生成飞书导入CSV"""
    with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS, extrasaction='ignore')
        writer.writeheader()
        for q in questions:
            row = {k: q.get(k, "") for k in OUTPUT_FIELDS}
            writer.writerow(row)

    print(f"  [DATA] CSV: {os.path.basename(output_path)} ({len(questions)}条)")
    return output_path


def generate_batch_summary(questions, batch_name):
    """批次汇总"""
    summary_path = os.path.join(OUTPUT_DIR, batch_name, f"{batch_name}_批次汇总.md")

    cat1_dist = {}
    for q in questions:
        cat1 = q.get("题目领域一级目录", "未知")
        cat1_dist[cat1] = cat1_dist.get(cat1, 0) + 1

    with open(summary_path, 'w', encoding='utf-8') as f:
        f.write(f"# 批次：{batch_name}\n\n")
        f.write(f"- **生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"- **题目数**: {len(questions)}\n\n")
        f.write(f"## 一级目录分布\n\n")
        for cat, count in sorted(cat1_dist.items(), key=lambda x: -x[1]):
            f.write(f"- {cat}: {count}题\n")
        f.write(f"\n## 题目列表\n\n")
        for i, q in enumerate(questions, 1):
            f.write(f"### {i}. {q.get('uid', '')} — {q.get('题目领域三级目录', '')}\n")
            f.write(f"- 概括: {q.get('任务概括', '')}\n")
            f.write(f"- 附件: {q.get('附件格式标签', '')}\n")
            f.write(f"- 产物: {q.get('产物格式标签', '')}\n")
            f.write(f"- 文件夹: {make_folder_name(q)}\n\n")

    return summary_path


def print_question_preview(question):
    """控制台预览"""
    print(f"""
{'='*60}
[LIST] {question.get('uid', '')} — {question.get('题目领域三级目录', '')}
{'='*60}
[GEN] {question.get('任务概括', '')}
[TYPE] {question.get('任务类型', '')} | [NAME] {question.get('标注专家姓名', '')}
[EXP] 出题人: {question.get('出题人的工作年限', '')} | [TIME] {question.get('人类所需完成时间', '')}
[ATTACH] {question.get('附件格式标签', '')} | [PKG] {question.get('产物格式标签', '')}
[FOLDER] {make_folder_name(question)}
{'='*60}""")
