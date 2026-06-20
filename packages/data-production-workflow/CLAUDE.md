# CLAUDE.md

## Project Overview

数据生产流水线 v3.3 — 附件先行架构 + 全面自检 + 模块化后端。为LLM评测生成高难度垂域题目，24个标准化字段。

## 网络资料与PDF附件检索规则

当任务涉及题目附件、PDF资料、政策文件、统计公报、行业报告、白皮书、年报时，必须使用 pdf-research 工作流。

### 强制流程

1. 不允许只用单一搜索源。
2. 每个主题至少生成 30 条 query（5级优先级矩阵）。
3. 至少覆盖政府、统计、监管、行业研究、企业官方五类来源中的三类。
4. 先搜网页，再从网页里提取 PDF 附件，不要只依赖 filetype:pdf。
5. 对每个候选进行8维打分（权威/标题/摘要/文件类型/年份/信任/重复/噪音），不过阈值不下载。
6. 下载后进行文件头验证（PDF以%PDF开头，XLSX以PK开头）。
7. 附件链接必须是可点击、可下载、来源明确的网址。
8. 若链接不可打开，必须替换，不得解释后继续使用。
9. 禁止使用网盘、论坛转载、文库搬运、公众号二转载。
10. 最终只推荐强相关附件，不为了凑数量保留弱相关资料。
11. 每批最多1个外国附件，中文附件优先。

### 评分规则

优先级从高到低：
1. 官方来源
2. 年份新
3. 与题目核心任务强相关
4. PDF可直接下载
5. 中文资料
6. 数据或政策含量高
7. 来源不重复
8. 能支撑题面和产物要求

## Quick Start

```bash
cd "C:/Users/31085/Desktop/数据生产工作流"
rm -rf "output/L1批次_MMDD" "output/_temp_dl"
echo '[]' > visited_domains.json  # 清域名记录，确保来源广泛
PYTHONIOENCODING=utf-8 python -u pipeline.py --n 10 --batch "L1批次_MMDD" --seed 42
```

### 运行测试

```bash
python -m pytest tests/test_core_modules.py -v   # 11个测试
```

## Architecture v3.3 — 模块化后端 + 四阶段管线

```
config/ (12 YAML配置文件)
    ↓
Phase 1: 附件搜索先行
  backend/search/query_planner.py       → 5级查询矩阵(30-60条query)
  backend/search/search_router.py       → 多源搜索路由
  backend/search/search_result_ranker.py → 8维候选打分
  backend/attachments/attachment_validator.py → HEAD预检+下载+文件头验证
  backend/attachments/attachment_reader.py    → pypdf/BS4/openpyxl深度解析
  backend/attachments/document_card_builder.py → Document Card结构化
  backend/attachments/attachment_dedup_service.py → SHA256/SimHash/Jaccard三层去重

Phase 2: 场景设计
  topic_generator.py → 基于Document Card + 风格变量设计场景

Phase 3: 题目生成
  backend/generation/skeleton_generator.py → 先生成骨架(风格变量注入)
  backend/generation/topic_writer.py       → 基于骨架写题面(AI感检测)
  backend/generation/step_generator.py     → 5-8步做题步骤
  backend/generation/checklist_generator.py → 7-9条"是否"checklist

Phase 3.5: 全面自检
  backend/guards/ai_smell_detector.py     → 30硬禁词+11模板句+7软警告
  backend/guards/topic_quality_checker.py → 14条题目质量规则
  backend/guards/diversity_guard.py       → 同批次去重(开头/骨架/任务/冲突)
  question_generator.py → self_check_full() + _normalize_steps_and_checklist() + _fix_attachment_urls()

Phase 4: 输出
  output_formatter.py → 24列CSV + 独立文件夹 + 飞书导入
```

### 题目格式要求

一整段自然连接，200-500字，不分板块，不空行，不用"背景："等标签。像真人在微信上给同事发消息一样自然。

**绝对禁止**：赋能、抓手、闭环、降本增效、多维度分析、系统梳理、全面分析、"2026年X月，一家...正在..."、"请结合...完成一份..." 等30+11个模式。

### 关键代码位置

| 文件 | 关键函数 |
|------|----------|
| `pipeline.py` | `run_pipeline_v3()` — v3.3主循环（含Phase 3.5自检） |
| `attachment_generator.py` | `search_attachments_for_category()` — Phase 1 分类搜索（兼容层） |
| `topic_generator.py` | `design_topic_from_attachments()` — Phase 2 附件感知场景设计 |
| `question_generator.py` | `build_stage2_prompt()` — Phase 3 prompt构建 |
| `question_generator.py` | `self_check_full()` — Phase 3.5 LLM全面自检 |
| `question_generator.py` | `_normalize_steps_and_checklist()` — 步骤/checklist格式规范化 |
| `question_generator.py` | `_fix_attachment_urls()` — L列附件URL修复 |
| `question_generator.py` | `_extract_checklist_text()` — 从dict智能提取checklist文本 |
| `backend/search/query_planner.py` | `build_query_matrix()` — 5级查询矩阵 |
| `backend/search/search_result_ranker.py` | `rank_search_result()` — 8维候选打分 |
| `backend/guards/ai_smell_detector.py` | `detect_ai_smell()` — AI感检测 |
| `backend/guards/topic_quality_checker.py` | `check_topic_quality()` — 题目质量检测 |
| `backend/guards/diversity_guard.py` | `check_batch_diversity()` — 多样性守卫 |
| `backend/attachments/document_card_builder.py` | `build_document_card()` — Document Card |
| `backend/attachments/attachment_dedup_service.py` | `check_duplicate()` — 三层去重 |
| `backend/attachments/attachment_validator.py` | `_validate_file_header()` — 文件头验证 |
| `backend/generation/skeleton_generator.py` | `generate_skeleton()` — 题目骨架 |
| `backend/generation/topic_writer.py` | `generate_topic_from_skeleton()` — 骨架→题面 |
| `backend/generation/step_generator.py` | `generate_steps()` — 做题步骤 |
| `backend/generation/checklist_generator.py` | `generate_checklist()` — 打分checklist |

### 9大分类域
互联网与平台业务 / 科技软件与AI工作流 / 游戏与互动内容 / 品牌市场与电商零售 / 投资战略、专业服务与企业经营 / 金融服务与财富投研 / 教育科研与生命科学 / 法律、政务与公共服务 / 房地产与大宗资产

### 配比
双附件5题 + 单附件2题 + 无附件3题 = 10题/批

### 产物格式轮换（基于UID尾数%6）
0→XLSX测算表 | 1→DOCX操作指南 | 2→HTML数据看板 | 3→PPTX演示文稿 | 4→JSON数据文件 | 5→Markdown简报

### 附件搜索策略
- 5级查询矩阵：L1权威中文(30%)→L2站点限定(25%)→L3数据源(25%)→L4竞品案例(10%)→L5英文备用(10%)
- 国内优先：自动追加 site:gov.cn/com.cn/edu.cn/org.cn 限定
- 被墙域名跳过：google.com/pdf.marketpublishers.com/bloomberg.com等
- 媒体类域名跳过：新闻/公众号/知乎/微博/门户网站等
- 纯英文附件降权：有中文来源时跳过纯英文行业报告
- 每批域名不重复，下载后校验文件≥1KB，真实文件名（非哈希）

## Quality Rules

### 虚构实体禁令
禁止编造虚构企业/游戏/品牌名。只用真实企业（美团/腾讯/阿里/字节/华为/小米/网易/比亚迪）或"某头部XX"通用指代。

### 字段规则
- J列：附件真实原始文件名
- L列：`附件N：YYYY年PDF格式《标题》，30字简介。数据来源：XXX。附件链接：https://URL`
- 无附件：J/K/L全部留空
- 标注专家后字段：全部空

### v3.3 质量规则汇总

**题目内容（14条）：**
1. 不能出现L1/L2/L3字样
2. 明确一个核心任务，不能多个并列
3. 任务需求完整且清晰
4. 背景内容和任务需求合理且合乎现实
5. 信息必须涉及具体场景
6. 必须有完整信息支撑任务完成
7. 必须有合理且完备的背景/约束条件
8. 背景条件不能脱离事实或缺失
9. 时间锚点只在有时效性时才出现
10. 决策逻辑符合现实，不逻辑混乱
11. 应该像给Agent/助理派发真实任务
12. 前后内容必须统一
13. 不能出现Markdown格式符号
14. 无附件题不得引用附件

**做题步骤（3条）：**
1. 4-8个步骤（有附件题必须有"从附件提取有效信息"+"用公开资料交叉核验"）
2. 顺序有逻辑性和合理性
3. 步骤与题目核心任务对应

**打分checklist（4条）：**
1. 7-9条，全部以"是否"开头
2. 每条可验证，不是流程空话
3. 必须包含防编造/防幻觉条款
4. 体现解题思路，有内容性判断

**AI感禁令：**
- 硬禁词30个：赋能/抓手/闭环/降本增效/多维度分析/系统梳理/全面分析/形成可执行建议/明确指出/从A、B、C等方面...
- 模板句11个：`2026年[0-9]*月，某.*正在` / `请结合.*完成一份` / `材料.*要.*随后.*再.*`...
- 软警告7个：准备评估/希望先看清/拿不准/担心...也担心...

**多样性要求：**
- 开头10字不雷同 / 同一种开头≤20% / 同一种语气≤30% / 骨架相似度<82% / 核心任务相似度<88%

**附件质量：**
- 8维评分（下载/格式/可提取/权威/时效/领域/数据密度/任务支撑），总分<70拒用
- 硬拒绝条件：下载失败/格式不符/<200字/弱相关/导航页/占位文件/重复/来源黑名单
