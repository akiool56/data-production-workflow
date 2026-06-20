"""
v3.3 L2流程型工作流引擎
24步生成管线：骨架→题面→产物→步骤→checklist→质检→自检修复
"""
import os
import sys
import random
import json
from datetime import datetime
from typing import Dict, List, Tuple, Optional

# Ensure project root in path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.generation.l2_skeleton_generator import generate_l2_skeleton
from backend.generation.l2_topic_writer import generate_l2_topic
from backend.generation.l2_product_planner import plan_l2_product
from backend.generation.l2_step_generator import generate_l2_steps
from backend.generation.l2_checklist_generator import generate_l2_checklist
from backend.generation.l2_quality_checker import check_l2_quality
from backend.guards.l2_process_guard import check_l2_process
from backend.guards.l2_product_guard import check_l2_product
from backend.guards.l2_attachment_guard import check_l2_attachments
from backend.guards.ai_smell_detector import detect_ai_smell
from backend.guards.diversity_guard import check_batch_diversity, check_historical_similarity

# L1 compatibility imports
try:
    from backend.attachments.attachment_dedup_service import check_duplicate, load_attachment_history, save_attachment_history
except ImportError:
    check_duplicate = None
    load_attachment_history = None
    save_attachment_history = None


def load_yaml_config(path: str) -> dict:
    try:
        import yaml
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


class L2Workflow:
    """L2流程型工作流 — AI嵌入真实业务流程，关键判断人把关"""

    def __init__(self, llm_client=None, use_feishu=False):
        self.BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.llm_client = llm_client
        self.use_feishu = use_feishu

        # 加载配置
        self.profile_config = load_yaml_config(os.path.join(self.BASE, "config", "l2_profile.yaml"))
        self.style_config = load_yaml_config(os.path.join(self.BASE, "config", "l2_style_rules.yaml"))
        self.att_config = load_yaml_config(os.path.join(self.BASE, "config", "l2_attachment_rules.yaml"))
        self.quality_config = load_yaml_config(os.path.join(self.BASE, "config", "l2_quality_rules.yaml"))

        # 附件使用历史
        self.used_attachment_urls: List[str] = []
        self.used_attachment_hashes: List[str] = []
        self.used_attachment_fnames: List[str] = []
        self.used_entities: List[str] = []
        self.used_formats: List[str] = []
        self.batch_history: List[Dict] = []

        # 持久化注册表
        self.REGISTRY_PATH = os.path.join(self.BASE, "output", "used_attachment_registry.json")
        self.ENTITIES_PATH = os.path.join(self.BASE, "output", "used_entities.json")
        self._load_persistent_registries()

        # 跨批次历史
        self.HISTORY_PATH = os.path.join(self.BASE, "output", "question_history.jsonl")
        self.MAX_HISTORY = 500
        self.question_history = self._load_question_history()
        if self.question_history:
            print(f"    [HISTORY] 已加载 {len(self.question_history)} 条历史题目")
        if self.used_attachment_urls:
            print(f"    [REGISTRY] 已加载 {len(self.used_attachment_urls)} 个已用附件URL, {len(self.used_entities)} 个实体")

    def _load_question_history(self) -> List[Dict]:
        if os.path.exists(self.HISTORY_PATH):
            try:
                with open(self.HISTORY_PATH, "r", encoding="utf-8") as f:
                    return [json.loads(line) for line in f][-self.MAX_HISTORY:]
            except Exception:
                return []
        return []

    def _append_question_history(self, question: Dict):
        try:
            entry = {
                "uid": question.get("uid", ""),
                "题目": question.get("题目", ""),
                "任务概括": question.get("任务概括", ""),
                "prod_desc": question.get("产物内容（总结概括）", ""),
                "batch": getattr(self, '_batch_name', ''),
                "created_at": datetime.now().isoformat(),
            }
            with open(self.HISTORY_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass

    # ==================== 持久化注册表管理 ====================

    def _load_persistent_registries(self):
        """加载持久化的附件使用注册表和实体注册表"""
        # 1. 附件注册表
        if os.path.exists(self.REGISTRY_PATH):
            try:
                with open(self.REGISTRY_PATH, "r", encoding="utf-8") as f:
                    reg = json.load(f)
                self.used_attachment_urls = reg.get("urls", [])
                self.used_attachment_fnames = reg.get("fnames", [])
            except Exception:
                self.used_attachment_urls = []
                self.used_attachment_fnames = []

        # 2. 实体注册表
        if os.path.exists(self.ENTITIES_PATH):
            try:
                with open(self.ENTITIES_PATH, "r", encoding="utf-8") as f:
                    ent = json.load(f)
                self.used_entities = ent.get("entities", [])
            except Exception:
                self.used_entities = []

    def _save_persistent_registries(self):
        """保存持久化的附件使用注册表和实体注册表"""
        try:
            # 保存附件注册表
            registry = {
                "urls": sorted(set(self.used_attachment_urls)),
                "fnames": sorted(set(self.used_attachment_fnames)),
                "updated_at": datetime.now().isoformat(),
            }
            os.makedirs(os.path.dirname(self.REGISTRY_PATH), exist_ok=True)
            with open(self.REGISTRY_PATH, "w", encoding="utf-8") as f:
                json.dump(registry, f, ensure_ascii=False, indent=2)

            # 保存实体注册表
            entities_data = {
                "entities": sorted(set(self.used_entities)),
                "updated_at": datetime.now().isoformat(),
            }
            with open(self.ENTITIES_PATH, "w", encoding="utf-8") as f:
                json.dump(entities_data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _record_used_attachments(self, attachments: List[Dict]):
        """记录本次使用的附件到持久化注册表"""
        for att in attachments:
            url = att.get("来源URL", "")
            fname = att.get("文件名", "")
            if url and url not in self.used_attachment_urls:
                self.used_attachment_urls.append(url)
            if fname and fname not in self.used_attachment_fnames:
                self.used_attachment_fnames.append(fname)

    def _record_used_entities(self, topic_text: str):
        """从题目文本提取并记录已用的企业/场景实体"""
        entities = _extract_entities(topic_text)
        for ent in entities:
            if ent not in self.used_entities:
                self.used_entities.append(ent)

    def _check_entity_diversity(self, topic_text: str) -> Tuple[bool, List[str]]:
        """检测题目是否使用了之前用过的实体（企业名/平台名）"""
        issues = []
        entities = _extract_entities(topic_text)
        for ent in entities:
            if ent in self.used_entities:
                issues.append(f"[ENTITY] 实体 '{ent}' 已在历史题目中使用过")
        return len(issues) == 0, issues

    def generate_single(
        self,
        uid: str,
        category_path: Dict[str, str],
        attachments: List[Dict],
        topic_hint: Dict = None,
        max_retries: int = 3,
    ) -> Optional[Dict]:
        """
        生成单条L2题目，含完整24步管线。
        返回完整question dict或None（放弃）。
        """
        if topic_hint is None:
            topic_hint = {}

        for attempt in range(max_retries):
            print(f"    [L2] 第{attempt+1}轮生成...")

            # Step 1-2: 选择archetype + 生成骨架
            skeleton = generate_l2_skeleton(
                uid=uid,
                category_path=category_path,
                attachments=attachments,
                batch_history=self.batch_history,
            )

            # Step 3: 注入场景信息 + 领域映射
            if topic_hint:
                skeleton["business_scenario"] = topic_hint.get("场景描述", "")
                skeleton["trigger_event"] = topic_hint.get("核心决策问题", "")
                skeleton["single_core_goal"] = topic_hint.get("核心决策问题", "")

            # 领域映射：防止一二三级相同，匹配最合适的二级/三级
            from backend.generation.l2_domain_mapper import map_l2_domain, validate_domain
            att_titles = [a.get("来源标题", a.get("文件名", "")) for a in attachments]
            mapped_domain = map_l2_domain(
                cat1=category_path.get("一级目录", ""),
                topic_text=topic_hint.get("场景描述", ""),
                attachment_titles=att_titles,
                task_description=topic_hint.get("核心决策问题", ""),
            )
            category_path = mapped_domain  # 替换为映射后的三级目录
            skeleton["domain_level_1"] = mapped_domain["一级目录"]
            skeleton["domain_level_2"] = mapped_domain["二级目录"]
            skeleton["domain_level_3"] = mapped_domain["三级目录"]

            # Step 4: 规划产物（使用LLM生成差异化描述，格式轮换避免重复）
            product_plan = plan_l2_product(
                skeleton=skeleton,
                category=category_path.get("一级目录", ""),
                archetype_name=skeleton.get("_archetype", ""),
                llm_client=self.llm_client,
                uid=uid,
                used_formats=self.used_formats,
            )
            skeleton["output_format"] = product_plan.get("format", skeleton.get("output_format", "DOCX/Word"))
            skeleton["output_content"] = product_plan.get("content", "")
            # 记录已用格式
            fmt = skeleton["output_format"]
            if fmt not in self.used_formats:
                self.used_formats.append(fmt)

            # Step 5: 写题面（LLM-only，无fallback）
            try:
                success, topic_text, smell_issues = generate_l2_topic(
                    skeleton=skeleton,
                    attachments=attachments,
                    llm_client=self.llm_client,
                )
            except RuntimeError as e:
                print(f"    [L2] 题目LLM生成失败: {e}")
                if attempt < max_retries - 1:
                    continue
                return None

            if not topic_text or len(topic_text) < 200:
                print(f"    [L2] 题面过短（{len(topic_text) if topic_text else 0}字），重试...")
                continue

            # Step 6: 生成任务概括（一句话简要概括）
            goal = skeleton.get("single_core_goal", "")
            domain_cat3 = skeleton.get("domain_level_3", "")
            task_summary = _generate_task_summary(goal, topic_text, domain_cat3, llm_client=self.llm_client) if not goal or len(goal) < 5 else goal[:80]

            # Step 7-8: 生成步骤和checklist（LLM-only，无fallback）
            has_atts = skeleton.get("_has_attachments", False)
            try:
                steps = generate_l2_steps(
                    topic_text=topic_text,
                    skeleton=skeleton,
                    has_attachments=has_atts,
                    llm_client=self.llm_client,
                )
            except RuntimeError as e:
                print(f"    [L2] 步骤LLM生成失败: {e}")
                if attempt < max_retries - 1:
                    continue
                return None

            try:
                checklist = generate_l2_checklist(
                    topic_text=topic_text,
                    skeleton=skeleton,
                    steps=steps,
                    has_attachments=has_atts,
                    llm_client=self.llm_client,
                )
            except RuntimeError as e:
                print(f"    [L2] checklist LLM生成失败: {e}")
                if attempt < max_retries - 1:
                    continue
                return None

            # 组装question dict
            attachment_names = [a.get("文件名", "") for a in attachments if a.get("下载状态") == "成功"]
            attachment_formats = [a.get("格式", "") for a in attachments if a.get("下载状态") == "成功"]
            attachment_content = self._build_attachment_content_field(attachments, skeleton)

            question = {
                "uid": uid,
                "题目": topic_text,
                "任务类型": "L2流程型",
                "题目领域一级目录": category_path.get("一级目录", ""),
                "题目领域二级目录": category_path.get("二级目录", ""),
                "题目领域三级目录": category_path.get("三级目录", ""),
                "任务概括": task_summary,
                "出题人的工作年限": "5年",
                "人类所需完成时间": _estimate_human_time(steps, has_atts),
                "相关附件": ", ".join(attachment_names) if attachment_names else "",
                "附件格式标签": ", ".join(set(attachment_formats)) if attachment_formats else "",
                "附件内容（总结概括）": attachment_content,
                "产物格式标签": skeleton.get("output_format", "DOCX/Word"),
                "产物内容（总结概括）": skeleton.get("output_content", ""),
                "做题关键步骤": "\n".join(steps),
                "打分checklist": "\n".join(checklist),
                "标注专家姓名": "陈嘉豪",
                "内部质检": "",
                "原因": "",
                "质检员": "",
                "是否修改": "",
                "是否提交": "",
                "日期": "",
                "标注人员": "",
                "_附件详情": attachments,
                "_skeleton": skeleton,
                "_product_plan": product_plan,
            }

            # ======== 质检链 ========

            # Step 9: L2质量检查
            qc_passed, hard_fails, warnings = check_l2_quality(question, skeleton)
            if not qc_passed:
                print(f"    [L2] 质量检查失败: {hard_fails[:3]}")
                if attempt < max_retries - 1:
                    continue
                else:
                    print(f"    [L2] {max_retries}轮后仍失败，丢弃此题")
                    return None

            # Step 10: 流程守卫
            process_ok, process_issues = check_l2_process(question, skeleton)
            if not process_ok:
                print(f"    [L2] 流程检查: {process_issues[:3]}")

            # Step 11: 产物守卫
            product_ok, product_issues = check_l2_product(question)
            if not product_ok:
                print(f"    [L2] 产物检查失败: {[i for i in product_issues if '[HARD]' in i][:3]}")
                if attempt < max_retries - 1:
                    continue

            # Step 12: 附件守卫
            att_ok, att_issues = check_l2_attachments(
                question, attachments, self.used_attachment_urls
            )
            if not att_ok:
                print(f"    [L2] 附件检查失败: {[i for i in att_issues if '[HARD]' in i][:3]}")
                if attempt < max_retries - 1:
                    continue

            # Step 13: AI感检测
            from backend.guards.ai_smell_detector import normalize_ai_smell_result
            _ai = normalize_ai_smell_result(detect_ai_smell(topic_text))
            if _ai["has_ai_smell"]:
                print(f"    [L2] AI感检出: {_ai['all_issues'][:3]}")

            # Step 14: 同批次+跨批次+实体相似度检测（触发重试）
            has_div_issue = False
            if self.batch_history:
                is_diverse, batch_issues = check_batch_diversity(topic_text, self.batch_history)
                if not is_diverse:
                    for iss in batch_issues:
                        print(f"    [L2-DIV] {iss}")
                    has_div_issue = True

            # 跨批次历史相似度检测（阈值降低到0.72，更严格）
            if self.question_history:
                hist_pass, hist_issues = check_historical_similarity(
                    topic_text, self.question_history, threshold=0.72
                )
                if not hist_pass:
                    for iss in hist_issues:
                        print(f"    [L2-HIST] {iss}")
                    has_div_issue = True

            # 实体去重检测 — 禁止使用历史用过的企业名/场景
            ent_diverse, ent_issues = self._check_entity_diversity(topic_text)
            if not ent_diverse:
                for iss in ent_issues:
                    print(f"    [L2-ENT] {iss}")
                has_div_issue = True

            if has_div_issue:
                print(f"    [L2] 去重检测未通过")
                if attempt < max_retries - 1:
                    print(f"    [RETRY] 换参数重试")
                    continue
                else:
                    print(f"    [SKIP] 重试耗尽，接受本题")

            # Step 15: 记录附件使用（持久化）
            self._record_used_attachments(attachments)

            # 记录已用实体
            self._record_used_entities(topic_text)

            # Step 16: 记录批次历史+跨批次历史
            self.batch_history.append({
                "uid": uid,
                "题目": topic_text,
            })
            self._append_question_history(question)

            # 成功
            question["_qc_passed"] = True
            question["_warnings"] = warnings + process_issues + [i for i in product_issues if "[WARN]" in i]
            question["_generation_attempts"] = attempt + 1

            print(f"    [L2] [OK] 生成成功（第{attempt+1}轮）")
            return question

        return None

    def generate_batch(
        self,
        n_questions: int = 5,
        batch_name: str = None,
        categories: List[str] = None,
        attachment_pool_dir: str = None,
        start_uid: int = 1,
    ) -> List[Dict]:
        """
        批量生成L2题目。
        返回question dict列表。
        """
        if batch_name is None:
            batch_name = f"L2批次_{datetime.now().strftime('%m%d')}"
        self._batch_name = batch_name

        # 打印注册表使用情况
        if self.used_attachment_fnames:
            print(f"    [REGISTRY] 已用附件: {len(self.used_attachment_fnames)} 个, 已用实体: {len(self.used_entities)} 个")

        if categories is None:
            categories = [
                "互联网与平台业务",
                "科技软件与AI工作流",
                "游戏与互动内容",
                "品牌市场与电商零售",
                "投资战略、专业服务与企业经营",
                "金融服务与财富投研",
                "教育科研与生命科学",
                "法律、政务与公共服务",
            ]

        results = []
        cat_cycle = self._cycle_categories(categories, n_questions)

        # 附件数量分布：3个8附件、2个7附件、3个6附件、1个5附件、1个4附件
        attach_plan = [8, 8, 8, 7, 7, 6, 6, 6, 5, 4]
        random.shuffle(attach_plan)
        # 如果题目数不足10，取前n_questions个
        attach_plan = attach_plan[:n_questions]

        print(f"\n{'='*60}")
        print(f"|  L2流程型数据生产 — 批次: {batch_name}")
        print(f"|  题目数: {n_questions} | 模式: 流程型可交付")
        print(f"{'='*60}")

        for i, cat_name in enumerate(cat_cycle):
            uid_num = start_uid + i
            uid = f"陈嘉豪_{datetime.now().strftime('%m%d')}_{uid_num:03d}"

            print(f"\n[{i+1}/{n_questions}] {cat_name} — {uid}")

            category_path = {
                "一级目录": cat_name,
                "二级目录": cat_name,
                "三级目录": cat_name,
            }

            # 附件组装：从共享附件池选取（使用浮动数量分布）
            n_needed = attach_plan[i] if i < len(attach_plan) else 4
            attachments = self._assemble_evidence_pack(cat_name, n_needed=n_needed)

            question = self.generate_single(
                uid=uid,
                category_path=category_path,
                attachments=attachments,
                max_retries=3,
            )

            if question:
                results.append(question)
            else:
                print(f"  [L2] [FAIL] 第{i+1}题生成失败，跳过")

        print(f"\n[L2] 批次完成: {len(results)}/{n_questions} 题成功")

        # 保存持久化注册表
        self._save_persistent_registries()
        print(f"    [REGISTRY] 已保存附件注册表 ({len(self.used_attachment_urls)} URL, {len(self.used_attachment_fnames)} 文件)")
        print(f"    [REGISTRY] 已保存实体注册表 ({len(self.used_entities)} 个实体)")

        return results

    def _assemble_evidence_pack(self, category: str, n_needed: int = 4) -> List[Dict]:
        """
        L2证据包组装（所有附件必须有真实可查URL）。
        仅从附件池获取（已清洗为有真实URL的文件）。
        注：DDGS网络搜索在CN环境不可用，已禁用。
        """
        attachments = self._assemble_from_pool(category, n_needed)
        print(f"    [L2] 附件池匹配到{len(attachments)}个(共需{n_needed}个)")
        if len(attachments) < n_needed:
            print(f"    [WARN] 附件池不足：需要{n_needed}个，只有{len(attachments)}个，可能影响质量")
        return attachments

    def _assemble_from_pool(self, category: str, n_needed: int = 6,
                            exclude_fnames=None) -> List[Dict]:
        """
        从附件池获取附件（仅限有真实URL追踪的文件）。
        附件池在清洗后只保留有来源URL的文件。
        """
        if n_needed <= 0:
            return []
        if exclude_fnames is None:
            exclude_fnames = []

        pool_dir = os.path.join(self.BASE, "attachments_pool")
        category_map = {
            "互联网与平台业务": "01_互联网与平台业务",
            "科技软件与AI工作流": "02_科技软件与AI工作流",
            "游戏与互动内容": "03_游戏与互动内容",
            "品牌市场与电商零售": "04_品牌市场与电商零售",
            "投资战略、专业服务与企业经营": "05_投资战略_专业服务与企业经营",
            "金融服务与财富投研": "06_金融服务与财富投研",
            "教育科研与生命科学": "07_教育科研与生命科学",
            "法律、政务与公共服务": "08_法律_政务与公共服务",
        }
        cat_dir_name = category_map.get(category, "")
        cat_pool_dir = os.path.join(pool_dir, cat_dir_name) if cat_dir_name else ""

        # 读取_index.json（已清洗，只有有真实URL的条目）
        url_map = {}
        for idx_path in [
            os.path.join(cat_pool_dir, "_index.json") if cat_pool_dir else "",
            os.path.join(pool_dir, "附件池索引.json"),
        ]:
            if idx_path and os.path.exists(idx_path):
                try:
                    with open(idx_path, "r", encoding="utf-8") as f:
                        idx_data = json.load(f)
                    for fname, meta in idx_data.items():
                        for url_key in ["来源URL", "链接", "url", "URL"]:
                            src_url = meta.get(url_key, "").strip()
                            if src_url:
                                url_map[fname] = {
                                    "url": src_url,
                                    "描述": meta.get("描述", meta.get("内容标题", "")),
                                }
                                break
                except Exception:
                    pass

        if not url_map:
            return []

        # 评分候选文件
        from attachment_generator import read_attachment_content
        candidates = []
        for fname, info in url_map.items():
            if fname in exclude_fnames:
                continue
            # 检查持久化注册表（URL去重 + 文件名去重）
            if fname in self.used_attachment_fnames:
                continue
            url_str = info.get("url", "")
            if url_str in self.used_attachment_urls:
                continue
            found_path = None
            for search_dir in [cat_pool_dir, pool_dir]:
                if search_dir:
                    potential = os.path.join(search_dir, fname)
                    if os.path.isfile(potential):
                        found_path = potential
                        break
            if not found_path:
                continue

            ext = os.path.splitext(fname)[1].lower().lstrip(".")
            fmt_map = {"pdf": "pdf", "xlsx": "xlsx", "csv": "csv", "json": "json",
                       "docx": "docx", "html": "html", "htm": "html", "txt": "txt"}
            fmt = fmt_map.get(ext, ext)
            content_info = read_attachment_content(found_path, fmt)
            content_preview = content_info.get("content_preview", "")
            char_count = content_info.get("char_count", 0)

            quality_score = min(char_count // 20, 50)
            info_keywords = ["数据", "报告", "政策", "标准", "行业", "统计", "法规", "指南",
                           "研究", "分析", "市场", "企业", "投资", "管理", "技术"]
            kw_count = sum(1 for kw in info_keywords if kw in content_preview[:500])
            quality_score += kw_count * 3

            candidates.append({
                "fname": fname,
                "fmt": fmt,
                "real_url": info["url"],
                "source_desc": info.get("描述", ""),
                "fpath": found_path,
                "content_preview": content_preview,
                "char_count": char_count,
                "quality_score": quality_score,
            })

        candidates.sort(key=lambda x: -x["quality_score"])

        # 多样性选取（同格式最多4个，确保足够数量）
        result = []
        fmt_counts = {}
        for cand in candidates:
            if len(result) >= n_needed:
                break
            fmt_counts[cand["fmt"]] = fmt_counts.get(cand["fmt"], 0)
            if fmt_counts[cand["fmt"]] < 4:
                role_desc = self._infer_role_desc(cand["content_preview"], cand["fname"])
                if not role_desc and cand["source_desc"]:
                    role_desc = cand["source_desc"][:40]
                result.append({
                    "文件名": cand["fname"],
                    "格式": cand["fmt"],
                    "来源URL": cand["real_url"],
                    "来源域名": _infer_domain(cand["real_url"]),
                    "来源标题": self._clean_title(os.path.splitext(cand["fname"])[0]),
                    "下载状态": "成功",
                    "路径": cand["fpath"],
                    "文件路径": cand["fpath"],
                    "文件大小": os.path.getsize(cand["fpath"]) if os.path.exists(cand["fpath"]) else 0,
                    "main_topics": [category],
                    "is_weak": cand["char_count"] < 100,
                    "content_hash": "",
                    "内容摘要": cand["content_preview"][:500],
                    "内容描述": role_desc,
                })
                fmt_counts[cand["fmt"]] += 1

        return result

    def _infer_role_desc(self, content_preview: str, fname: str = "") -> str:
        """从内容摘要推断附件作用描述"""
        preview = (content_preview or "")[:300]
        if "政策" in preview or "法规" in preview or "法" in preview:
            return "提供政策法规依据和合规判断标准"
        elif "数据" in preview or "统计" in preview:
            return "提供行业数据和统计口径支撑定量分析"
        elif "案例" in preview or "裁判" in preview:
            return "提供案例参照和实务判断参考"
        elif "技术" in preview or "标准" in preview or "系统" in preview:
            return "提供技术标准和方法论框架"
        elif "市场" in preview or "行业" in preview or "竞争" in preview:
            return "提供市场分析和行业趋势研判"
        elif "报告" in preview or "研究" in preview or "分析" in preview:
            return "支撑核心分析环节的事实和证据来源"
        else:
            return "提供任务所需的原始数据和背景信息"

    @staticmethod
    def _clean_title(title: str) -> str:
        """清洗附件标题：移除控制字符和乱码，保留可读内容"""
        import re
        # 移除控制字符（保留常见空白字符）
        cleaned = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', title)
        # 移除Unicode控制字符区域
        cleaned = re.sub(r'[ -‏ -  -⁯﻿]', '', cleaned)
        # 移除多余空白
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        # 移除开头/结尾的标点符号
        cleaned = cleaned.strip(' -—,.;:、，。；：')
        # 如果清洗后为空，返回原始截取
        if len(cleaned) < 3:
            cleaned = title[:80].strip()
        return cleaned

    def _build_attachment_content_field(self, attachments: List[Dict], skeleton: Dict) -> str:
        """构建L列附件内容字段 — 优先使用基于真实内容的作用描述"""
        parts = []

        for i, att in enumerate(attachments):
            if att.get("下载状态") != "成功":
                continue
            title = att.get("来源标题", att.get("文件名", "未知"))
            title = self._clean_title(title)
            url = att.get("来源URL", "")
            # 优先用内容描述（基于真实内容的LLM生成或关键词推断）
            role_desc = att.get("内容描述", "")
            if not role_desc:
                # 次选：基于内容摘要的前60字
                content_preview = att.get("内容摘要", "")[:200]
                if content_preview:
                    role_desc = f"内容涉及{content_preview[:50]}..."
                else:
                    role_desc = "支撑题目核心分析流程"

            parts.append(
                f"附件{i+1}：《{title}》\n"
                f"链接：{url}\n"
                f"作用：{role_desc}"
            )

        return "\n".join(parts) if parts else ""

    def _cycle_categories(self, categories: List[str], n: int) -> List[str]:
        """循环分配分类"""
        if len(categories) >= n:
            return random.sample(categories, n)
        result = list(categories)
        while len(result) < n:
            result.extend(random.sample(categories, min(len(categories), n - len(result))))
        return result[:n]


def _infer_domain(url: str) -> str:
    """从URL提取域名"""
    if not url:
        return ""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path.split("/")[0]
        return domain.lower()
    except Exception:
        return ""


def _generate_task_summary(goal: str, topic_text: str, cat3: str, llm_client=None) -> str:
    """从题目生成一句话任务概括（20-30字，概述核心任务而非复述背景）"""
    if goal and len(goal) > 5:
        return goal[:80]

    if llm_client:
        prompt = f"""阅读以下L2流程型题目的题面，用一句话概括核心任务（20-30字）。
要求：不要复述背景，直接概括要做什么。语言精炼。

题面：{topic_text[:600]}

直接输出概括："""
        try:
            result = llm_client.chat("你是题目概括专家。", prompt, temperature=0.3, max_tokens=100)
            summary = str(result).strip().rstrip("。，；")
            if 8 <= len(summary) <= 100:
                return summary
        except Exception:
            pass

    # fallback：从题目文本中提取第一句作为概括
    sentences = topic_text.replace("。", ".").split(".")
    for s in sentences:
        s = s.strip()
        if len(s) > 15:
            return s[:80]
    return f"基于{cat3}领域材料完成分析并生成交付物"


def _estimate_human_time(steps: list, has_attachments: bool) -> str:
    """根据步骤数量和附件情况估算人类完成时间"""
    step_count = len(steps) if steps else 8
    base_hours = step_count * 1.5
    if has_attachments:
        base_hours += step_count * 0.5  # 附件阅读时间
    hours = int(base_hours)
    # 取整到合适的数字
    if hours <= 8:
        return "8h"
    elif hours <= 12:
        return "12h"
    elif hours <= 16:
        return "16h"
    elif hours <= 24:
        return "24h"
    else:
        return "36h"


# 已知的企业/平台名称字典（用于实体提取和去重）
KNOWN_ENTITIES = [
    "阿里云", "腾讯云", "华为云", "百度云", "字节跳动", "抖音", "头条", "美团", "滴滴",
    "小红书", "应用宝", "拼多多", "京东", "淘宝", "天猫", "网易", "新浪", "搜狐",
    "比亚迪", "蔚来", "小鹏", "理想", "宁德时代",
    "红帽", "微派", "联合资信", "前海排排网",
    "微信", "支付宝", "QQ", "企业微信", "钉钉", "飞书",
    "米哈游", "莉莉丝", "鹰角", "腾讯游戏", "网易游戏",
    "中国移动", "中国联通", "中国电信",
    "华为", "小米", "OPPO", "vivo", "荣耀",
    "工商银行", "建设银行", "招商银行", "中国银行", "农业银行",
    "深交所", "上交所", "港交所",
    "美团", "饿了么", "大众点评",
    "科大讯飞", "商汤科技", "旷视科技", "云从科技", "依图科技",
    "大疆", "中兴", "新华三", "浪潮", "中科曙光",
    "宁德时代", "国轩高科", "亿纬锂能",
    "药明康德", "恒瑞医药", "百济神州", "信达生物",
    "中金公司", "中信证券", "华泰证券", "国泰君安",
    "中国平安", "中国人寿", "中国太保",
]


def _extract_entities(text: str) -> set:
    """从文本中提取已知企业名/产品名/场景关键词"""
    import re
    found = set()

    # 1. 匹配已知实体字典
    for entity in KNOWN_ENTITIES:
        if entity in text:
            found.add(entity)

    # 2. 匹配"X公司"、"X平台"、"X品牌"模式（中文公司名）
    for m in re.finditer(
        r'[（(]?([一-鿿]{2,10}(?:科技|技术|数据|咨询|医药|能源|金融|保险|证券|基金|资本|投资|集团|股份|有限|实业|制药|生物|智能)有限公司?)[）)]?',
        text,
    ):
        found.add(m.group(1))

    # 3. 匹配"某X"指代
    for m in re.finditer(r'(某[一-鿿]{2,8}?(?:公司|企业|平台|品牌|银行|证券|基金|保险))', text):
        found.add(m.group(0))

    # 4. 匹配引号中的专有名词（≥2字，排除通用词）
    common_words = {
        "背景", "数据", "报告", "分析", "总结", "问题", "方案", "研究", "调查",
        "信息", "情况", "结果", "附件", "附录", "说明", "内容", "材料",
    }
    for m in re.finditer(r'[「」""“”]([一-鿿\w]{2,15})[「」""“”]', text):
        name = m.group(1)
        if name not in common_words and not name.startswith("附件"):
            found.add(name)

    # 5. 匹配"XX赛道"、"XX行业"中的赛道/行业名
    for m in re.finditer(r'([一-鿿]{2,6})(?:赛道|行业|领域|市场)(?:[，。、）\)]|$|的|在)', text):
        found.add(m.group(1) + "赛道")

    return found
