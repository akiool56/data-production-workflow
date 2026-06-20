"""
二期 L1 探索型 数据生产流水线
用法:
  python pipeline_L1.py --n 10 --batch my_L1_batch
特点:
  - 短prompt (50-500字为主)
  - 0-3个附件 (40%无附件)
  - 4-8个关键步骤
  - 信息检索、证据核验、摘要判断
"""
import os
import sys
import json
import argparse
import random
import time
import shutil
from datetime import datetime

from config import OUTPUT_DIR, L1_DEFAULTS
from topic_generator import generate_topic_batch, assign_metadata, get_all_category_paths
from attachment_generator import generate_all_attachments
from question_generator import generate_full_question
from output_formatter import (
    save_question_to_folder, generate_feishu_csv,
    generate_batch_summary, print_question_preview, make_folder_name,
)


def run_pipeline_l1(n_questions=10, batch_name=None, uid_date=None, start_uid=1):
    """L1探索型 生产流水线"""
    task_type = "L1探索型"

    today_str = datetime.now().strftime('%m%d')  # e.g. 0612

    if batch_name is None:
        batch_name = f"L1批次_{today_str}"
    if uid_date is None:
        uid_date = today_str

    batch_dir = os.path.join(OUTPUT_DIR, batch_name)
    os.makedirs(batch_dir, exist_ok=True)

    print(f"""
{'='*60}
|     二期 L1探索型 数据生产流水线                          |
|     目标: {n_questions} 题 | 批次: {batch_name}                  |
|     类型: L1探索型 (短prompt / 0-3附件 / 4-8步骤)        |
{'='*60}
""")

    all_cat_paths = get_all_category_paths()
    used_scenarios = set()
    used_cat2_recent = []
    used_patterns = []
    all_questions = []

    uid_counter = start_uid
    no_attach_count = 0
    attempts = 0
    max_attempts = n_questions * 3

    # 附件配比预规划：50%双附件(5) + 20%单附件(2) + 30%无附件(3)
    attach_plan = [2] * 5 + [1] * 2 + [0] * 3
    random.shuffle(attach_plan)
    # 如果数量不对自动调整
    while len(attach_plan) < n_questions:
        attach_plan.append(0)
    attach_plan = attach_plan[:n_questions]
    plan_idx = 0

    while len(all_questions) < n_questions and attempts < max_attempts:
        attempts += 1

        # 选题（避免重复二级目录）
        available = [p for p in all_cat_paths if p["二级目录"] not in used_cat2_recent[-5:]]
        if len(available) < 3:
            available = all_cat_paths
            used_cat2_recent = []
        cat_path = random.choice(available)
        used_cat2_recent.append(cat_path["二级目录"])

        n_attach_target = attach_plan[plan_idx]
        plan_idx += 1

        print(f"\n{'─'*60}")
        print(f"  [{len(all_questions)+1}/{n_questions}] 尝试#{attempts}")
        print(f"  >> {cat_path['一级目录']} > {cat_path['二级目录']}")
        print(f"  [TASK] {task_type}" + (" [L1无附件]" if n_attach_target == 0 else f" [附件×{n_attach_target}]"))
        print(f"{'─'*60}")

        try:
            # 选题
            topics = generate_topic_batch(1, used_scenarios, used_patterns, task_type=task_type)
            if not topics:
                continue
            topic = topics[0]

            metadata = assign_metadata(topic)
            print(f"  [TIME] {metadata.get('完成时间', '?')} / [EXP] {metadata.get('专家年限', '?')}")

            # 附件获取
            if n_attach_target == 0:
                attachments = []
                print(f"  [ATTACH] 无附件模式")
            else:
                n_att = min(n_attach_target, 2)
                work_dir = os.path.join(batch_dir, f"_work_{uid_counter:03d}")
                attachments = generate_all_attachments(topic, work_dir, n_att, task_type=task_type)

            # 完整题目生成
            uid = f"陈嘉豪_{uid_date}_{uid_counter:03d}"
            question = generate_full_question(topic, metadata, attachments, uid)

            if not question or len(question.get("题目", "")) < 15:
                print("  [WARN] 题目太短或为空")
                continue

            # 保存
            attachment_folder = attachments if attachments else []
            save_question_to_folder(question, attachment_folder, batch_name)
            print_question_preview(question)

            # 清理
            try:
                shutil.rmtree(work_dir)
            except:
                pass

            all_questions.append(question)
            used_patterns.append(topic.get("句式", ""))
            if not attachments:
                no_attach_count += 1
            uid_counter += 1

        except Exception as e:
            print(f"  [FAIL] 失败: {e}")
            continue

    # 汇总
    print(f"\n{'='*60}")
    print(f"  完成! {len(all_questions)}/{n_questions} | 尝试: {attempts}")
    print(f"  配比: 双附件={attach_plan.count(2)} 单附件={attach_plan.count(1)} 无附件={attach_plan.count(0)}")
    print(f"{'='*60}")

    if all_questions:
        generate_feishu_csv(all_questions, os.path.join(batch_dir, f"{batch_name}_飞书导入.csv"))
        generate_batch_summary(all_questions, batch_name)

        json_path = os.path.join(batch_dir, f"{batch_name}_完整数据.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(all_questions, f, ensure_ascii=False, indent=2)

        print(f"\n>> 输出路径: {batch_dir}")
        print(f">> 飞书CSV: {batch_dir}/{batch_name}_飞书导入.csv")

        for q in all_questions:
            print(f"   L-- {make_folder_name(q)}/")

    return all_questions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="二期 L1探索型 数据生产流水线")
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--batch", type=str, default=None)
    parser.add_argument("--date", type=str, default=None, help="UID日期，如0612，默认取当天")
    parser.add_argument("--start-uid", type=int, default=1, help="UID起始编号，如5表示从005开始")
    parser.add_argument("--seed", type=int, default=None)

    args = parser.parse_args()
    if args.seed:
        random.seed(args.seed)

    run_pipeline_l1(n_questions=args.n, batch_name=args.batch, uid_date=args.date, start_uid=args.start_uid)
