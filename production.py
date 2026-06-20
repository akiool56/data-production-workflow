"""
生产级批量生成（与 pipeline.py 一致，增加了更多质量控制）
"""
import os
import sys
import json
import argparse
import random
import time
import shutil
from datetime import datetime

from config import OUTPUT_DIR, FEISHU_APP_ID, FEISHU_APP_SECRET, FEISHU_BASE_TOKEN, FEISHU_TABLE_ID
from topic_generator import generate_topic_batch, assign_metadata, get_all_category_paths
from attachment_generator import generate_all_attachments
from question_generator import generate_full_question
from output_formatter import (
    save_question_to_folder, generate_feishu_csv,
    generate_batch_summary, print_question_preview, make_folder_name,
)


def run_production_batch(n=10, batch_name=None, start_uid=1, use_feishu=False):
    if batch_name is None:
        batch_name = f"prod_{datetime.now().strftime('%Y%m%d_%H%M')}"

    batch_dir = os.path.join(OUTPUT_DIR, batch_name)
    os.makedirs(batch_dir, exist_ok=True)

    print(f"""
============================================================
|     垂域高难度题目数据生产 - 生产模式 v2.0                |
|     目标: {n} 题 | 批次: {batch_name}                   |
|     飞书: {'[OK] 开启' if use_feishu else '[FAIL] 关闭'}       |
============================================================
""")

    all_cat_paths = get_all_category_paths()
    used_scenarios = set()
    used_cat2_recent = []
    used_patterns = []
    all_questions = []

    uid_counter = start_uid
    attempts = 0
    max_attempts = n * 4

    while len(all_questions) < n and attempts < max_attempts:
        attempts += 1

        # 选题（避免重复二级目录）
        available = [p for p in all_cat_paths if p["二级目录"] not in used_cat2_recent[-5:]]
        if len(available) < 3:
            available = all_cat_paths
            used_cat2_recent = []

        cat_path = random.choice(available)
        used_cat2_recent.append(cat_path["二级目录"])

        print(f"\n{'='*60}")
        print(f"  [{len(all_questions)}/{n}] 尝试#{attempts}")
        print(f"  >> {cat_path['一级目录']} > {cat_path['二级目录']}")
        print(f"{'='*60}")

        try:
            topics = generate_topic_batch(1, used_scenarios, used_patterns)
            if not topics:
                continue
            topic = topics[0]

            metadata = assign_metadata(topic)
            print(f"  [TIME] {metadata.get('完成时间', '?')} / [EXP] {metadata.get('专家年限', '?')}")

            n_att = topic.get("建议附件数量", random.randint(3, 6))
            work_dir = os.path.join(batch_dir, f"_work_{uid_counter:03d}")
            attachments = generate_all_attachments(topic, work_dir, n_att)

            if not attachments or len(attachments) < 2:
                print("  [WARN] 附件不足")
                continue

            uid = f"data_{uid_counter:03d}"
            question = generate_full_question(topic, metadata, attachments, uid)

            if not question or len(question.get("题目", "")) < 300:
                print("  [WARN] 题目太短")
                continue

            save_question_to_folder(question, attachments, batch_name)
            print_question_preview(question)

            # 清理工作目录
            try:
                shutil.rmtree(work_dir)
            except:
                pass

            all_questions.append(question)
            used_patterns.append(topic.get("句式", ""))
            uid_counter += 1

        except Exception as e:
            print(f"  [FAIL] 失败: {e}")
            continue

    # 汇总
    print(f"\n{'='*60}")
    print(f"  完成! {len(all_questions)}/{n} | 尝试: {attempts} | 成功率: {len(all_questions)/attempts*100:.1f}%")
    print(f"{'='*60}")

    if all_questions:
        generate_feishu_csv(all_questions, os.path.join(batch_dir, f"{batch_name}_飞书导入.csv"))
        generate_batch_summary(all_questions, batch_name)

        json_path = os.path.join(batch_dir, f"{batch_name}_完整数据.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(all_questions, f, ensure_ascii=False, indent=2)

        # 飞书API
        if use_feishu and all_questions:
            upload_to_feishu_prod(all_questions, batch_dir)

    return all_questions


def upload_to_feishu_prod(questions, batch_dir):
    """生产模式飞书写入"""
    try:
        from feishu_api import FeishuClient

        fc = FeishuClient(
            app_id=FEISHU_APP_ID,
            app_secret=FEISHU_APP_SECRET,
            base_token=FEISHU_BASE_TOKEN,
            table_id=FEISHU_TABLE_ID,
        )

        print(f"\n>> 写入飞书多维表格...")
        for i, q in enumerate(questions):
            attachments_data = q.get("_附件详情", [])
            tokens = []
            for att in attachments_data:
                fp = att.get("路径", "")
                if fp and os.path.exists(fp):
                    try:
                        tokens.append({
                            "file_token": fc.upload_file_to_bitable(fp, att.get("文件名", "")),
                            "name": att.get("文件名", "")
                        })
                    except Exception as e:
                        print(f"    [WARN] 上传失败: {e}")

            try:
                rid = fc.create_record(fc.build_question_record(q, tokens))
                q["_feishu_record_id"] = rid
                print(f"    [OK] [{i+1}/{len(questions)}] {q['uid']}")
            except Exception as e:
                print(f"    [FAIL] [{i+1}/{len(questions)}] {e}")

            time.sleep(0.6)
    except Exception as e:
        print(f"[FAIL] 飞书异常: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--batch", type=str, default=None)
    parser.add_argument("--start-uid", type=int, default=1)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--feishu", action="store_true")

    args = parser.parse_args()
    if args.seed:
        random.seed(args.seed)

    run_production_batch(n=args.n, batch_name=args.batch, start_uid=args.start_uid, use_feishu=args.feishu)
