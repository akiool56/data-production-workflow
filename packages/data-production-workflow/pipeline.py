"""
垂域高难度题目数据生产流水线 v3.3 — 模块化后端 + 附件先行架构 + 全面自检
用法: python pipeline.py --n 10 --batch L1批次_MMDD --seed 42           # L2流程型(默认)
      python pipeline.py --n 10 --batch L1批次_MMDD --mode l1 --seed 42  # L1探索型
      python pipeline.py --n 10 --mode auto --seed 42                     # 自动判断
"""
import os
import sys
import json
import argparse
import random
import time
import shutil
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    OUTPUT_DIR, FEISHU_APP_ID, FEISHU_APP_SECRET,
    FEISHU_BASE_TOKEN, FEISHU_TABLE_ID, BASE_DIR, CATEGORY_SEARCH_DOMAINS,
)
from topic_generator import design_topic_from_attachments, assign_metadata
from attachment_generator import search_attachments_for_category, reset_foreign_attachment_count
from question_generator import (
    generate_full_question, validate_single_analysis_format,
    _auto_fix, self_check_full, _normalize_steps_and_checklist,
    _fix_attachment_urls,
)
from output_formatter import (
    save_question_to_folder,
    generate_feishu_csv,
    generate_batch_summary,
    print_question_preview,
    make_folder_name,
)
from backend.workflows.workflow_router import get_workflow_profile, verify_l1_isolation


def ensure_dirs():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def upload_to_feishu(questions, batch_dir):
    try:
        from feishu_api import FeishuClient
        fc = FeishuClient(FEISHU_APP_ID, FEISHU_APP_SECRET)
        for q in questions:
            record = fc.build_question_record(q)
            try:
                record_id = fc.create_record(record)
                q["_feishu_record_id"] = record_id
            except Exception as e:
                print(f"      [FAIL] 写入失败: {e}")
            time.sleep(0.5)
        mapping_path = os.path.join(batch_dir, "飞书记录映射.json")
        mapping = {q["uid"]: q.get("_feishu_record_id", "") for q in questions}
        with open(mapping_path, "w", encoding="utf-8") as f:
            json.dump(mapping, f, ensure_ascii=False, indent=2)
        return True
    except ImportError:
        return False
    except Exception as e:
        print(f"\n[FAIL] 飞书写入异常: {e}")
        return False


def run_pipeline_v3(n_questions=10, batch_name=None, start_uid=1, use_feishu=False):
    """
    v3 附件先行架构：
    Phase 1: 按分类域搜索真实附件
    Phase 2: 基于附件元数据设计场景
    Phase 3: 生成单分析格式题目
    Phase 4: 输出CSV+文件夹
    """
    if batch_name is None:
        batch_name = f"L1批次_{datetime.now().strftime('%m%d')}"

    print("=" * 60)
    print(f"|     数据生产流水线 v3.3 — 模块化后端+附件先行+全面自检    |")
    print(f"|     批次: {batch_name}                              |")
    print(f"|     题目数: {n_questions} | L1探索型                  |")
    print("=" * 60)

    ensure_dirs()
    reset_foreign_attachment_count()
    batch_dir = os.path.join(OUTPUT_DIR, batch_name)
    os.makedirs(batch_dir, exist_ok=True)

    all_categories = list(CATEGORY_SEARCH_DOMAINS.keys())
    random.shuffle(all_categories)

    attach_plan = [2]*5 + [1]*2 + [0]*3
    random.shuffle(attach_plan)

    today_str = datetime.now().strftime("%m%d")
    used_scenarios = set()
    all_questions = []
    failed_count = 0
    category_idx = 0

    question_temperatures = []

    for i in range(n_questions):
        n_att = attach_plan[i]
        uid = f"陈嘉豪_{today_str}_{start_uid + i:03d}"
        current_temp = round(random.uniform(0.78, 0.95), 2)
        cat_name = all_categories[category_idx % len(all_categories)]
        category_idx += 1

        print("")
        print("-" * 60)
        print(f"  [{i+1}/{n_questions}] {uid}")
        print(f"  >> {cat_name}（附件目标: {n_att}个）")
        print("-" * 60)

        try:
            print(f"\n  [Phase 1] 附件搜索: {cat_name}")
            attachments = []
            if n_att > 0:
                attachments = search_attachments_for_category(cat_name, n_target=n_att)
                for a in attachments:
                    status = a.get("下载状态", "?")
                    fname = (a.get("文件名", "?") or "?")[:40]
                    domain = a.get("来源域名", "?")
                    marker = "[OK]" if status == "成功" else "[WARN]"
                    print(f"    {marker} {fname} <- {domain}")
            else:
                print(f"    无附件模式")

            cat_path = {
                "一级目录": cat_name,
                "二级目录": cat_name,
                "三级目录": cat_name,
            }

            print(f"\n  [Phase 2] 场景设计")
            topic = design_topic_from_attachments(cat_path, attachments, used_scenarios)
            if not topic:
                print(f"    [FAIL] 场景设计失败")
                failed_count += 1
                continue

            decision = topic.get("核心决策问题", "?")
            print(f"    决策: {decision[:60]}")

            print(f"\n  [Phase 3] 题目生成")
            metadata = assign_metadata(topic)
            tm = metadata.get("完成时间", "?")
            ex = metadata.get("专家年限", "?")
            print(f"    [TIME] {tm} / [EXP] {ex}")

            question = generate_full_question(topic, metadata, attachments, uid, temperature=current_temp)
            question_temperatures.append((uid, current_temp))
            if not question or len(question.get("题目", "")) < 50:
                print(f"    [FAIL] 题目质量不足")
                failed_count += 1
                continue

            format_issues = validate_single_analysis_format(question)
            if format_issues:
                shown = "; ".join(format_issues[:3])
                print(f"    [WARN] 格式问题: {shown}")
                question = _auto_fix(question, format_issues, topic, attachments)

            print(f"\n  [Phase 3.5] 全面自检（题目+步骤+checklist）")
            passed, report, fixed_q = self_check_full(question, attachments)
            if fixed_q and isinstance(fixed_q, dict):
                print(f"    [FIX] 自检发现问题，已自动修复")
                for k in ["题目", "任务概括", "产物格式标签", "产物内容（总结概括）",
                          "做题关键步骤", "打分checklist", "附件格式标签", "附件内容（总结概括）"]:
                    if k in fixed_q and fixed_q[k]:
                        question[k] = fixed_q[k]
                _normalize_steps_and_checklist(question)
                passed = True

            if not passed:
                print(f"    [WARN] 全面自检未通过，但继续输出（问题已记录）")
                question["_self_check_report"] = report[:2000] if len(report) > 2000 else report
            else:
                question["_self_check_report"] = report[:2000] if len(report) > 2000 else report
                print(f"    [OK] 自检通过")

            _normalize_steps_and_checklist(question)
            _fix_attachment_urls(question, attachments)

            folder_path, copied_files = save_question_to_folder(question, attachments, batch_name)

            print("=" * 60)
            summary = topic.get("场景摘要", question.get("任务概括", ""))
            print(f"[OK] {uid} — {summary}")
            print("=" * 60)
            att_short = question.get("相关附件", "(无)")[:50]
            fmt_tag = question.get("产物格式标签", "")
            q_preview = question.get("题目", "")[:120]
            print(f"  附件: {att_short}")
            print(f"  产物: {fmt_tag}")
            print(f"  题目: {q_preview}...")

            temp_dir = os.path.join(BASE_DIR, "output", "_temp_dl")
            if os.path.exists(temp_dir):
                try:
                    shutil.rmtree(temp_dir)
                except:
                    pass

            q_start = question.get('题目', '')[:10]
            similar_starts = [q for q in all_questions if q.get('题目', '')[:10] == q_start]
            if similar_starts:
                print(f'    [WARN] 开头10字与已有题目雷同，可能需要关注')
            all_questions.append(question)
            if topic.get("场景摘要"):
                used_scenarios.add(topic["场景摘要"])

        except Exception as e:
            import traceback
            print(f"  [FAIL] {e}")
            traceback.print_exc()
            failed_count += 1
            continue

    print("")
    print("=" * 60)
    print(f"  完成! 成功: {len(all_questions)} | 失败: {failed_count}")
    print("=" * 60)

    if all_questions:
        csv_path = os.path.join(batch_dir, f"{batch_name}_飞书导入.csv")
        generate_feishu_csv(all_questions, csv_path)
        generate_batch_summary(all_questions, batch_name)

        json_path = os.path.join(batch_dir, f"{batch_name}_完整数据.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(all_questions, f, ensure_ascii=False, indent=2)

        if use_feishu:
            upload_to_feishu(all_questions, batch_dir)

        print(f"\n  [DATA] CSV: {batch_name}_飞书导入.csv ({len(all_questions)}条)")
        print(f"\n>> 输出路径: {batch_dir}")
        print(f">> 飞书CSV: {csv_path}")
        print(f"\n>> 生成的文件夹:")
        for q in all_questions:
            print(f"   L-- {make_folder_name(q)}/")

    return all_questions


def run_pipeline(n_questions=10, batch_name=None, start_uid=1, use_feishu=False):
    return run_pipeline_v3(n_questions, batch_name, start_uid, use_feishu)


def run_pipeline_l2(n_questions=5, batch_name=None, start_uid=1, use_feishu=False, llm_client=None):
    if batch_name is None:
        batch_name = f"L2批次_{datetime.now().strftime('%m%d')}"

    if llm_client is None:
        try:
            from llm_client import client as llm_client
        except Exception:
            llm_client = None

    from backend.workflows.l2_workflow import L2Workflow

    workflow = L2Workflow(llm_client=llm_client, use_feishu=use_feishu)

    results = workflow.generate_batch(
        n_questions=n_questions,
        batch_name=batch_name,
        start_uid=start_uid,
    )

    if not results:
        print("[L2] 没有成功生成的题目")
        return results

    batch_dir = os.path.join(OUTPUT_DIR, batch_name)
    os.makedirs(batch_dir, exist_ok=True)

    for q in results:
        try:
            atts = q.get("_附件详情", [])
            for att in atts:
                if "文件路径" in att and "路径" not in att:
                    att["路径"] = att["文件路径"]
            save_question_to_folder(q, atts, batch_name)
        except Exception as e:
            print(f"  [WARN] 保存题目{q.get('uid','?')}失败: {e}")

    try:
        feishu_csv_path = os.path.join(batch_dir, f"{batch_name}_飞书导入.csv")
        generate_feishu_csv(results, feishu_csv_path)
    except Exception as e:
        print(f"  [WARN] 飞书CSV生成失败: {e}")

    try:
        full_json_path = os.path.join(batch_dir, f"{batch_name}_完整数据.json")
        with open(full_json_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"  [DATA] 完整数据: {os.path.basename(full_json_path)}")
    except Exception as e:
        print(f"  [WARN] 完整数据JSON生成失败: {e}")

    try:
        generate_batch_summary(results, batch_name)
    except Exception as e:
        print(f"  [WARN] 批次汇总生成失败: {e}")

    if use_feishu:
        upload_to_feishu(results, batch_dir)

    print(f"\n[L2] 批次完成: {len(results)}/{n_questions} 题 → {batch_dir}")
    return results


def main():
    parser = argparse.ArgumentParser(description="数据生产流水线 v3.3 — L1探索型 + L2流程型")
    parser.add_argument("--n", type=int, default=None)
    parser.add_argument("--batch", type=str, default=None)
    parser.add_argument("--start-uid", type=int, default=1)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--feishu", action="store_true", help="启用飞书API直写")
    parser.add_argument(
        "--mode", type=str, default="l2", choices=["l1", "l2", "auto"],
        help="工作流模式: l1=探索型快评, l2=流程型可交付(默认), auto=自动判断"
    )

    args = parser.parse_args()

    if args.seed:
        random.seed(args.seed)

    resolved_mode = get_workflow_profile(args.mode)
    print(f"\n[ROUTER] 模式: --mode {args.mode} → profile={resolved_mode}")

    if not verify_l1_isolation():
        print("[ROUTER] [ERROR] L1配置文件已被改动，为安全起见中止。请检查config/l1_profile.yaml。")
        sys.exit(1)

    if resolved_mode == "l2":
        n = args.n if args.n is not None else 10
        run_pipeline_l2(
            n_questions=n,
            batch_name=args.batch,
            start_uid=args.start_uid,
            use_feishu=args.feishu,
        )
    else:
        n = args.n if args.n is not None else 10
        run_pipeline_v3(
            n_questions=n,
            batch_name=args.batch,
            start_uid=args.start_uid,
            use_feishu=args.feishu,
        )


if __name__ == "__main__":
    main()
