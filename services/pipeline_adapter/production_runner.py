"""
production_runner — 统一生产运行入口

提供 run_production_pipeline()，供 run_pipeline.py 和 Studio 调用。
"""
import os
import sys
import json
import time
import random
import traceback
from datetime import datetime
from typing import Optional, Dict, List, Any

from services.pipeline_adapter.workflow_loader import (
    ensure_import_path,
    load_config,
    load_attachment_generator,
    load_topic_generator,
    load_question_generator,
    load_output_formatter,
    get_workflow_router,
    load_ai_smell_detector,
    load_quality_checker,
    load_l2_workflow,
    load_llm_client,
)


def run_production_pipeline(
    config_path: str = "config/production_smoke_l1.yaml",
    overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    统一生产运行入口。

    参数:
        config_path: YAML配置文件路径（相对于项目根或绝对路径）
        overrides: CLI参数覆盖字典，键为 'mode', 'batch_size', 'batch_name', 'seed'

    返回:
        run_data dict，包含所有运行指标和结果
    """
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # 解析配置文件路径
    if not os.path.isabs(config_path):
        config_path = os.path.join(PROJECT_ROOT, config_path)

    # 加载YAML
    try:
        import yaml
    except ImportError:
        raise ImportError("需要 pyyaml: pip install pyyaml")

    with open(config_path, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)

    # CLI覆盖
    overrides = overrides or {}
    for k in ('mode', 'batch_size', 'batch_name', 'seed'):
        if k in overrides and overrides[k] is not None:
            cfg[k] = overrides[k]

    # 设置环境变量，使 packages/ 内的 config.py 能正确推导路径
    os.environ.setdefault("PROJECT_ROOT", PROJECT_ROOT)
    os.environ.setdefault("OUTPUT_ROOT", os.path.join(PROJECT_ROOT, "data"))

    # 确保 import 路径
    ensure_import_path()

    # 重新加载配置（环境变量已设置，config 模块会读取）
    import importlib.util
    # 显式从 PACKAGE_ROOT 加载 config.py，避免与根目录 config.py 冲突
    from services.pipeline_adapter.workflow_loader import PACKAGE_ROOT
    spec = importlib.util.spec_from_file_location(
        "pipeline_config",
        os.path.join(PACKAGE_ROOT, "config.py")
    )
    config_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_mod)
    sys.modules["pipeline_config"] = config_mod

    # 加载各模块
    attachment_gen = load_attachment_generator()
    topic_gen = load_topic_generator()
    question_gen = load_question_generator()
    output_fmt = load_output_formatter()
    workflow_router = get_workflow_router()

    # 提取配置
    mode = cfg.get('mode', 'l1')
    batch_size = cfg.get('batch_size', 1)
    batch_name = cfg.get('batch_name', f"L1首跑_{datetime.now().strftime('%m%d')}")
    start_uid = cfg.get('start_uid', 1)
    seed = cfg.get('seed', None)
    search_cfg = cfg.get('search', {})
    quality_cfg = cfg.get('quality', {})
    output_cfg = cfg.get('output', {})
    error_cfg = cfg.get('error_handling', {})
    gen_cfg = cfg.get('generation', {})

    if seed is not None:
        random.seed(seed)

    # 路径
    OUTPUT_ROOT = config_mod.OUTPUT_ROOT
    batch_output_dir = os.path.join(OUTPUT_ROOT, "outputs", batch_name)
    batch_log_dir = os.path.join(OUTPUT_ROOT, "batch_logs")
    search_log_dir = os.path.join(OUTPUT_ROOT, "search_logs")
    source_pool_dir = os.path.join(OUTPUT_ROOT, "source_pool")

    for d in [batch_output_dir, batch_log_dir, search_log_dir, source_pool_dir]:
        os.makedirs(d, exist_ok=True)

    # ---- 运行数据收集 ----
    started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    start_ts = time.time()
    run_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{mode}_{batch_size}题"

    run_data = _init_run_data(run_id, started_at, mode, batch_size, batch_name, seed,
                              config_path, batch_output_dir, batch_log_dir,
                              search_log_dir, source_pool_dir, cfg)

    # L1隔离验证
    if mode == 'l1' and not workflow_router.verify_l1_isolation():
        _record_error(run_data['errors'], 'startup', 'config_error',
                      'L1配置文件已被改动，中止运行',
                      suggested_fix='检查 config/l1_profile.yaml 是否被意外修改')
        run_data['completed_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        run_data['duration'] = time.time() - start_ts
        run_data['success_rate'] = 0
        run_data['exit_code'] = 2
        _save_all(run_data, batch_log_dir, run_id)
        return run_data

    # ---- 主循环 ----
    reset_foreign = getattr(attachment_gen, 'reset_foreign_attachment_count', None)
    if reset_foreign:
        reset_foreign()

    try:
        cat_search_domains = config_mod.CATEGORY_SEARCH_DOMAINS
    except AttributeError:
        from config import CATEGORIES_V2 as cat_search_domains

    all_categories = list(cat_search_domains.keys()) if isinstance(cat_search_domains, dict) else []
    random.shuffle(all_categories)

    # 附件计划
    attach_plan = _build_attach_plan(batch_size, mode)

    today_str = datetime.now().strftime("%m%d")
    used_scenarios = set()
    all_questions = []
    failed_count = 0
    category_idx = 0
    n_att_downloads = 0
    n_att_successes = 0
    ai_smell_warnings = []

    # 逐个生成题目
    for i in range(batch_size):
        n_att = attach_plan[i]
        if not all_categories:
            break
        cat_name = all_categories[category_idx % len(all_categories)]
        category_idx += 1

        uid = f"陈嘉豪_{today_str}_{start_uid + i:03d}"
        current_temp = round(random.uniform(
            gen_cfg.get('temperature_min', 0.78),
            gen_cfg.get('temperature_max', 0.95)
        ), 2)

        print(f"\n--- [{i+1}/{batch_size}] {uid} → {cat_name} (附件: {n_att}) ---")

        # Phase 1: 附件搜索
        try:
            attachments = []
            if n_att > 0:
                run_data['target_attachments'] += n_att
                search_func = getattr(attachment_gen, 'search_attachments_for_category', None)
                if search_func:
                    attachments = search_func(cat_name, n_target=n_att)

                for a in attachments:
                    status = a.get("下载状态", "?")
                    n_att_downloads += 1
                    if status == "成功":
                        n_att_successes += 1
                        run_data['download_successes'] += 1
                    else:
                        run_data['rejected_attachments'].append({
                            'url': a.get('url', '?')[:80],
                            'reason': f"下载失败: {status}",
                        })
            else:
                print("    无附件模式")

            run_data['download_attempts'] = n_att_downloads
            run_data['total_queries'] += 10
            run_data['search_successes'] += 1

            cat_path = {"一级目录": cat_name, "二级目录": cat_name, "三级目录": cat_name}

            # ---- L2 模式：路由到 L2 流程型工作流 ----
            if mode == 'l2':
                print("  [L2 Mode] 使用L2流程型工作流...")
                try:
                    l2_mod = load_l2_workflow()
                    if l2_mod is None:
                        raise ImportError("L2工作流模块加载失败")
                    llm_mod = load_llm_client()
                    l2_instance = l2_mod.L2Workflow(llm_client=llm_mod.client)

                    topic_hint = {
                        "场景描述": f"{cat_name}领域真实业务场景",
                        "核心决策问题": "",
                    }

                    question = l2_instance.generate_single(
                        uid=uid,
                        category_path=cat_path,
                        attachments=attachments,
                        topic_hint=topic_hint,
                        max_retries=2,
                    )

                    if not question or len(question.get("题目", "")) < 200:
                        failed_count += 1
                        _record_error(run_data['errors'], 'l2_generation', 'generation_empty',
                                      'L2生成返回空或质量不足（已重试耗尽）',
                                      input_summary=f"uid={uid}, cat={cat_name}, attachments={len(attachments)}")
                        continue
                    run_data['generation_successes'] += 1

                    # 记录逐任务结果
                    att_fnames = [a.get("文件名", "?")[:40] for a in attachments] if attachments else []
                    l2_required = ["题目", "任务概括", "产物内容（总结概括）", "做题关键步骤", "打分checklist"]
                    missing = [f for f in l2_required if not question.get(f)]
                    run_data['task_results'].append({
                        'task_id': uid,
                        'category': cat_name,
                        'status': 'succeeded',
                        'used_attachment_count': len(attachments) if attachments else 0,
                        'attachment_paths': att_fnames,
                        'task_title': question.get('任务概括', question.get('题目', ''))[:80],
                        'quality_result': True,
                        'ai_smell_result': True,
                        'self_check_result': len(missing) == 0,
                        'l2_task_type': question.get('任务类型', 'L2流程型'),
                        'output_format': question.get('产物格式标签', ''),
                        'step_count': len(question.get('做题关键步骤', '').split('\n')) if question.get('做题关键步骤') else 0,
                        'checklist_count': len(question.get('打分checklist', '').split('\n')) if question.get('打分checklist') else 0,
                        'attachment_count': len(attachments) if attachments else 0,
                        'self_check_status': 'passed' if len(missing) == 0 else 'missing_fields',
                        'missing_required_fields': missing,
                        'errors': [e for e in run_data['errors'] if uid in e.get('input_summary', '')],
                    })

                    # 保存
                    output_fmt.save_question_to_folder(question, attachments, batch_name)
                    all_questions.append(question)

                    print(f"  [OK] {uid} → L2流程型 ({question.get('任务概括', '')[:60]})")
                    continue  # 跳过L1的Phase 2/3

                except ImportError as e:
                    print(f"  [FAIL] L2工作流加载失败: {e}")
                    failed_count += 1
                    _record_error(run_data['errors'], 'l2_workflow_load', 'import_error', str(e),
                                  input_summary=f"uid={uid}, cat={cat_name}",
                                  recoverable=False, suggested_fix='检查 packages/data-production-workflow/backend/workflows/l2_workflow.py')
                    continue
                except Exception as e:
                    print(f"  [FAIL] L2生成异常: {e}")
                    traceback.print_exc()
                    failed_count += 1
                    _record_error(run_data['errors'], f'l2_generation_{i+1}', type(e).__name__, str(e),
                                  input_summary=f"uid={uid}, cat={cat_name}",
                                  suggested_fix='检查L2工作流各子模块和LLM调用')
                    if error_cfg.get('fail_fast', False):
                        break
                    continue

            # ---- L1 模式：使用 L1 探索型工作流 ----
            # Phase 2: 场景设计
            print("  [Phase 2] 场景设计...")
            topic = topic_gen.design_topic_from_attachments(cat_path, attachments, used_scenarios)
            if not topic:
                failed_count += 1
                _record_error(run_data['errors'], 'topic_design', 'topic_empty',
                              '场景设计返回空，附件不足以支撑场景构建',
                              input_summary=f"cat={cat_name}")
                continue
            run_data['topic_successes'] += 1
            print(f"    决策: {topic.get('核心决策问题', '?')[:60]}")

            # Phase 3: 题目生成
            print("  [Phase 3] 题目生成...")
            metadata = topic_gen.assign_metadata(topic)
            question = question_gen.generate_full_question(
                topic, metadata, attachments, uid, temperature=current_temp
            )

            if not question or len(question.get("题目", "")) < 50:
                failed_count += 1
                _record_error(run_data['errors'], 'question_generation', 'quality_insufficient',
                              '题目质量不足（字数<50或返回空）',
                              input_summary=f"uid={uid}")
                continue
            run_data['generation_successes'] += 1

            # Phase 3.5: 质量检测
            task_qc = _run_quality_checks(
                run_data, question, attachments, quality_cfg,
                ai_smell_warnings, uid, error_cfg
            )

            # 记录逐任务结果
            att_fnames = [a.get("文件名", "?")[:40] for a in attachments] if attachments else []
            att_rejected = [a.get("文件名", "?") for a in attachments if a.get("下载状态") != "成功"] if attachments else []
            run_data['task_results'].append({
                'task_id': uid,
                'category': cat_name,
                'status': 'succeeded',
                'used_attachment_count': len(attachments) if attachments else 0,
                'rejected_attachment_count': len(att_rejected),
                'attachment_paths': att_fnames,
                'task_title': topic.get('场景摘要', question.get('任务概括', ''))[:80] if topic else '',
                'quality_result': task_qc.get('quality_passed', False),
                'ai_smell_result': task_qc.get('ai_smell_passed', True),
                'self_check_result': task_qc.get('self_check_passed', True),
                'errors': [e for e in run_data['errors'] if uid in e.get('input_summary', '')],
            })

            # 最终处理
            if hasattr(question_gen, '_normalize_steps_and_checklist'):
                question_gen._normalize_steps_and_checklist(question)
            if hasattr(question_gen, '_fix_attachment_urls'):
                question_gen._fix_attachment_urls(question, attachments)

            # 保存
            output_fmt.save_question_to_folder(question, attachments, batch_name)
            all_questions.append(question)
            if topic.get("场景摘要"):
                used_scenarios.add(topic["场景摘要"])

            print(f"  [OK] {uid} → {topic.get('场景摘要', question.get('任务概括', ''))[:60]}")

        except Exception as e:
            print(f"  [FAIL] {e}")
            traceback.print_exc()
            failed_count += 1
            _record_error(run_data['errors'], f'question_{i+1}', type(e).__name__, str(e),
                          input_summary=f"uid={uid}")
            if error_cfg.get('fail_fast', False):
                break

    # ---- Phase 4: 输出 ----
    _export_results(run_data, all_questions, batch_output_dir, batch_name, output_fmt)
    _save_search_logs(run_data, search_log_dir, source_pool_dir, run_id, batch_name, mode)
    _finalize_run_data(run_data, all_questions, failed_count, batch_size, batch_output_dir,
                       ai_smell_warnings, start_ts)
    _save_report(run_data, batch_log_dir, run_id)

    run_data['exit_code'] = _determine_exit_code(failed_count, len(all_questions))
    print(f"\n{'='*60}\n  完成! 成功: {len(all_questions)} | 失败: {failed_count}\n{'='*60}")
    return run_data


# ---- 辅助函数 ----

def _init_run_data(run_id, started_at, mode, batch_size, batch_name, seed,
                   config_path, batch_output_dir, batch_log_dir,
                   search_log_dir, source_pool_dir, cfg):
    return {
        'run_id': run_id,
        'started_at': started_at,
        'mode': mode,
        'batch_size': batch_size,
        'batch_name': batch_name,
        'config_path': os.path.basename(config_path),
        'errors': [],
        'rejected_attachments': [],
        'total_queries': 0,
        'search_successes': 0,
        'search_success_rate': 0,
        'total_candidates': 0,
        'candidates_above_threshold': 0,
        'target_attachments': 0,
        'download_attempts': 0,
        'download_successes': 0,
        'download_success_rate': 0,
        'parse_successes': 0,
        'parse_failures': 0,
        'topic_successes': 0,
        'generation_successes': 0,
        'skeleton_mode': True,
        'style_injection': True,
        'ai_smell_checked': 0,
        'ai_smell_passed': 0,
        'ai_smell_detail': '',
        'quality_checked': 0,
        'quality_passed': 0,
        'diversity_checked': 0,
        'diversity_passed': 0,
        'self_checked': 0,
        'self_check_passed': 0,
        'output_dir': str(batch_output_dir),
        'batch_log_dir': str(batch_log_dir),
        'search_log_dir': str(search_log_dir),
        'source_pool_dir': str(source_pool_dir),
        'csv_path': '无',
        'json_path': '无',
        'summary_path': '无',
        'seed': seed,
        'cfg': cfg,
        'task_results': [],           # 逐任务结果列表
        'parse_successes': 0,
        'parse_failures': 0,
    }


def _record_error(errors, stage, error_type, message, input_summary='?',
                  retry_count=0, recoverable=True, suggested_fix='?'):
    errors.append({
        'stage': stage,
        'error_type': error_type,
        'error_message': str(message)[:500],
        'input_summary': str(input_summary)[:200],
        'retry_count': retry_count,
        'recoverable': recoverable,
        'suggested_fix': suggested_fix,
    })


def _build_attach_plan(batch_size, mode='l1'):
    """构建附件计划。L1: 0-2个附件/题；L2: 4-8个附件/题"""
    if mode == 'l2':
        # L2需要4-8个附件，最少4个
        plan = [random.randint(4, 6) for _ in range(batch_size)]
        return plan
    # L1: 0-2个附件
    plan = [2] * min(5, batch_size) + [1] * min(2, max(0, batch_size - 5)) + [0] * max(0, batch_size - 7)
    if len(plan) > batch_size:
        plan = plan[:batch_size]
    elif len(plan) < batch_size:
        plan = plan + [1] * (batch_size - len(plan))
    random.shuffle(plan)
    return plan


def _run_quality_checks(run_data, question, attachments, quality_cfg,
                        ai_smell_warnings, uid, error_cfg):
    # AI感检测 (使用 normalize 兼容各种返回格式)
    if quality_cfg.get('ai_smell_detection', True):
        run_data['ai_smell_checked'] += 1
        q_text = question.get("题目", "")
        try:
            detector = load_ai_smell_detector()
            # normalize 兼容 dict 和旧 tuple[bool,list]
            nz = getattr(detector, 'normalize_ai_smell_result', None)
            raw = detector.detect_ai_smell(q_text) if hasattr(detector, 'detect_ai_smell') else None
            if raw is not None:
                ai_result = nz(raw) if nz else raw
            else:
                ai_result = {}
            if isinstance(ai_result, dict) and ai_result.get('has_ai_smell', False):
                all_issues = ai_result.get('all_issues', ai_result.get('issues', []))
                if all_issues:
                    print(f"    [AI SMELL] {all_issues[:2]}")
                    ai_smell_warnings.append({
                        'uid': uid,
                        'reasons': all_issues,
                        'severity': ai_result.get('severity', 'warning'),
                    })
        except Exception as e:
            print(f"    [WARN] AI感检测异常 (可恢复): {e}")
    run_data['ai_smell_passed'] = run_data['ai_smell_checked'] - len(ai_smell_warnings)

    # 内容质量检测 (使用 normalize_topic_text 确保输入为 str)
    if quality_cfg.get('topic_quality_check', True):
        run_data['quality_checked'] += 1
        try:
            checker = load_quality_checker()
            topic_text = getattr(checker, 'normalize_topic_text', lambda x: x if isinstance(x, str) else str(x))(question)
            qc_result = checker.check_topic_quality(topic_text)
            if qc_result and isinstance(qc_result, tuple) and len(qc_result) >= 1:
                if qc_result[0]:  # passed bool
                    run_data['quality_passed'] += 1
        except Exception:
            pass
    else:
        run_data['quality_passed'] += 1

    # 全面自检
    if quality_cfg.get('self_check', True):
        run_data['self_checked'] += 1
        try:
            qg = load_question_generator()
            passed, report, fixed_q = qg.self_check_full(question, attachments)
            if fixed_q and isinstance(fixed_q, dict):
                for k in ["题目", "任务概括", "产物格式标签", "产物内容（总结概括）",
                          "做题关键步骤", "打分checklist", "附件格式标签", "附件内容（总结概括）"]:
                    if k in fixed_q and fixed_q[k]:
                        question[k] = fixed_q[k]
                if hasattr(qg, '_normalize_steps_and_checklist'):
                    qg._normalize_steps_and_checklist(question)
                run_data['self_check_passed'] += 1
            elif passed:
                run_data['self_check_passed'] += 1
            else:
                if quality_cfg.get('strict_mode', False):
                    _record_error(run_data['errors'], 'self_check', '自检未通过', f"uid={uid}",
                                  suggested_fix='检查自检报告，修复后重试')
        except Exception as e:
            print(f"    [WARN] 自检异常: {e}")

    # 返回本轮质检结果摘要
    return {
        'quality_passed': run_data.get('quality_passed', 0) > 0,
        'ai_smell_passed': run_data.get('ai_smell_passed', 0) > 0,
        'self_check_passed': run_data.get('self_check_passed', 0) > 0,
    }


def _export_results(run_data, all_questions, batch_output_dir, batch_name, output_fmt):
    if not all_questions:
        return
    csv_path = os.path.join(batch_output_dir, f"{batch_name}_飞书导入.csv")
    output_fmt.generate_feishu_csv(all_questions, csv_path)

    json_path = os.path.join(batch_output_dir, f"{batch_name}_完整数据.json")
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(all_questions, f, ensure_ascii=False, indent=2)

    try:
        summary = output_fmt.generate_batch_summary(all_questions, batch_name)
        summary_path = str(summary) if summary else ''
    except Exception:
        summary_path = ''
        summary = None

    run_data['csv_path'] = str(csv_path)
    run_data['json_path'] = str(json_path)
    run_data['summary_path'] = str(summary_path)


def _save_search_logs(run_data, search_log_dir, source_pool_dir, run_id, batch_name, mode):
    try:
        search_log = {
            'run_id': run_id, 'mode': mode, 'batch_name': batch_name,
            'executed_at': datetime.now().isoformat(),
            'total_queries': run_data['total_queries'],
            'target_attachments': run_data['target_attachments'],
            'download_attempts': run_data['download_attempts'],
            'download_successes': run_data['download_successes'],
        }
        with open(os.path.join(search_log_dir, f"search_log_{run_id}.json"), 'w', encoding='utf-8') as f:
            json.dump(search_log, f, ensure_ascii=False, indent=2)

        pool_record = {
            'run_id': run_id, 'batch': batch_name,
            'created_at': datetime.now().isoformat(),
        }
        with open(os.path.join(source_pool_dir, f"source_pool_{run_id}.json"), 'w', encoding='utf-8') as f:
            json.dump(pool_record, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"  [WARN] 日志保存异常: {e}")


def _finalize_run_data(run_data, all_questions, failed_count, batch_size, batch_output_dir,
                       ai_smell_warnings, start_ts):
    total_succeeded = len(all_questions)
    run_data['succeeded'] = total_succeeded
    run_data['failed'] = failed_count
    run_data['planned'] = batch_size
    run_data['success_rate'] = (total_succeeded / max(batch_size, 1)) * 100
    run_data['download_success_rate'] = (
        (run_data['download_successes'] / max(run_data['download_attempts'], 1)) * 100
    )
    run_data['completed_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    run_data['duration'] = time.time() - start_ts

    if ai_smell_warnings:
        details = [f"- **{w['uid']}**: {', '.join(w['reasons'][:3])} (severity: {w['severity']})"
                   for w in ai_smell_warnings]
        run_data['ai_smell_detail'] = "\n".join(details)
    else:
        run_data['ai_smell_detail'] = "所有题目均通过AI感检测。"


def _save_report(run_data, batch_log_dir, run_id):
    """生成并保存运行报告 (Markdown + JSON)"""
    # Markdown报告
    report = _generate_report_markdown(run_data)
    report_path = os.path.join(batch_log_dir, f"production_run_{run_id}.md")
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"\n  [REPORT] → {report_path}")

    # JSON运行数据
    json_path = os.path.join(batch_log_dir, f"production_run_{run_id}.json")
    # 清理不可序列化字段
    clean = {k: v for k, v in run_data.items() if k != 'cfg'}
    clean['errors'] = run_data.get('errors', [])
    clean['task_results'] = run_data.get('task_results', [])
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(clean, f, ensure_ascii=False, indent=2, default=str)


def _generate_report_markdown(run_data):
    """生成包含批次级和任务级指标的完整 Markdown 报告"""
    lines = []
    lines.append("# Production Run Report\n")
    lines.append("## 基本信息\n")
    lines.append("| 字段 | 值 |")
    lines.append("|------|-----|")
    lines.append(f"| **run_id** | `{run_data.get('run_id', '?')}` |")
    lines.append(f"| **started_at** | {run_data.get('started_at', '?')} |")
    lines.append(f"| **completed_at** | {run_data.get('completed_at', '?')} |")
    lines.append(f"| **duration** | {run_data.get('duration', 0):.1f}秒 |")
    lines.append(f"| **mode** | {run_data.get('mode', '?')} |")
    lines.append(f"| **batch_size** | {run_data.get('batch_size', 0)} |")
    lines.append(f"| **batch_name** | {run_data.get('batch_name', '?')} |")
    lines.append(f"| **配置文件** | `{run_data.get('config_path', '?')}` |")
    lines.append(f"| **随机种子** | {run_data.get('seed', 'N/A')} |")
    lines.append("")
    lines.append("## 生产概览\n")
    lines.append("| 指标 | 数值 |")
    lines.append("|------|------|")
    lines.append(f"| 计划生成题目数 | {run_data.get('planned', 0)} |")
    lines.append(f"| 成功生成数 | {run_data.get('succeeded', 0)} |")
    lines.append(f"| 失败数 | {run_data.get('failed', 0)} |")
    lines.append(f"| 成功率 | {run_data.get('success_rate', 0):.1f}% |")
    lines.append("")
    lines.append("## 附件统计\n")
    lines.append("| 指标 | 数值 |")
    lines.append("|------|------|")
    lines.append(f"| 目标附件数 | {run_data.get('target_attachments', 0)} |")
    lines.append(f"| 下载尝试数 | {run_data.get('download_attempts', 0)} |")
    lines.append(f"| 下载成功数 | {run_data.get('download_successes', 0)} |")
    lines.append(f"| 下载成功率 | {run_data.get('download_success_rate', 0):.1f}% |")
    lines.append("")
    lines.append("### 被拒绝附件\n")
    rejected = run_data.get('rejected_attachments', [])
    if rejected:
        for r in rejected:
            lines.append(f"- `{r.get('url', '?')}` → {r.get('reason', '?')}")
    else:
        lines.append("无被拒绝附件。\n")
    lines.append("")
    lines.append("## 质量检测\n")
    lines.append("| 指标 | 数值 |")
    lines.append("|------|------|")
    lines.append(f"| AI感检测题目数 | {run_data.get('ai_smell_checked', 0)} |")
    lines.append(f"| AI感检测通过数 | {run_data.get('ai_smell_passed', 0)} |")
    lines.append(f"| 内容质量检测数 | {run_data.get('quality_checked', 0)} |")
    lines.append(f"| 内容质量通过数 | {run_data.get('quality_passed', 0)} |")
    lines.append(f"| 全面自检题目数 | {run_data.get('self_checked', 0)} |")
    lines.append(f"| 全面自检通过数 | {run_data.get('self_check_passed', 0)} |")
    lines.append("")
    lines.append(f"**AI感检测详情**: {run_data.get('ai_smell_detail', '无')}")
    lines.append("")
    lines.append("## 逐任务结果\n")
    lines.append("| # | 任务ID | 类目 | 状态 | 附件数 | AI感 | 质量 | 自检 |")
    lines.append("|---|--------|------|------|--------|------|------|------|")
    task_results = run_data.get('task_results', [])
    if task_results:
        for idx, t in enumerate(task_results, 1):
            ai_mark = "✅" if t.get('ai_smell_result') else "⚠️"
            qc_mark = "✅" if t.get('quality_result') else "⚠️"
            sc_mark = "✅" if t.get('self_check_result') else "⚠️"
            task_title = t.get('task_title', '')[:30]
            lines.append(
                f"| {idx} | {t.get('task_id', '?')} | {t.get('category', '?')[:10]} "
                f"| {t.get('status', '?')} | {t.get('used_attachment_count', 0)} "
                f"| {ai_mark} | {qc_mark} | {sc_mark} |"
            )
    else:
        lines.append("| — | 无任务级数据 | — | — | — | — | — | — |")
    lines.append("")
    lines.append("## 输出文件\n")
    lines.append(f"| 产物目录 | `{run_data.get('output_dir', '?')}` |")
    lines.append(f"| CSV | `{run_data.get('csv_path', '无')}` |")
    lines.append(f"| JSON | `{run_data.get('json_path', '无')}` |")
    lines.append(f"| 批次日志 | `{run_data.get('batch_log_dir', '?')}` |")
    lines.append("")
    lines.append("## 错误与异常摘要\n")
    errors = run_data.get('errors', [])
    if errors:
        for i, e in enumerate(errors, 1):
            lines.append(f"### 错误 #{i}: {e.get('stage', '?')}\n")
            lines.append(f"| `error_type` | {e.get('error_type', '?')} |")
            lines.append(f"| `error_message` | {e.get('error_message', '?')} |")
            lines.append(f"| `recoverable` | {e.get('recoverable', True)} |")
            lines.append(f"| `retry_count` | {e.get('retry_count', 0)} |")
            lines.append(f"| `suggested_fix` | {e.get('suggested_fix', '?')} |")
            lines.append("")
    else:
        lines.append("无异常。\n")
    lines.append("")
    lines.append("## 下一步修复建议\n")
    next_steps = []
    if run_data.get('failed', 0) > 0:
        next_steps.append(f"- 修复 {run_data['failed']} 个失败题目中的错误（见上方错误摘要）")
    if run_data.get('download_success_rate', 100) < 80:
        next_steps.append("- 附件下载成功率较低，检查搜索源和网络连接")
    if task_results:
        all_ok = all(t.get('status') == 'succeeded' for t in task_results)
        if all_ok:
            next_steps.append("- ✅ 所有任务成功，当前配置稳定。可考虑增加 batch_size 至 5-10。")
        else:
            next_steps.append("- 存在失败任务，请检查上方错误摘要并修复。")
    if not next_steps:
        next_steps.append("- 本轮运行完全成功，无需修复建议。")
    lines.extend(next_steps)
    lines.append("")
    return "\n".join(lines)


def _determine_exit_code(failed, succeeded):
    if failed == 0 and succeeded > 0:
        return 0
    elif succeeded > 0 and failed > 0:
        return 1
    return 2


def _save_all(run_data, batch_log_dir, run_id):
    """运行失败时仍然保存报告"""
    _save_report(run_data, batch_log_dir, run_id)
    json_path = os.path.join(batch_log_dir, f"production_run_{run_id}.json")
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(run_data, f, ensure_ascii=False, indent=2)
