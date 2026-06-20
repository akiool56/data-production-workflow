# 数据生产工作流 — 更新日志 (CHANGELOG)

> 记录从 v3.0 到 v3.3 的所有架构演进、功能新增、Bug修复

---

## v3.3 (2026-06-15 ~ 2026-06-16) — 模块化重构 + 质量系统升级

### 🏗️ 架构重构

#### 配置外置：config.py(721行) → 12个YAML文件
```
config/
├── category_search_domains.yaml    # 9大分类域搜索配置（优先源/站点限定/搜索词）
├── query_matrix_rules.yaml         # 5级查询矩阵模板+占比约束
├── source_whitelist.yaml           # 来源白名单
├── source_blacklist.yaml           # 来源黑名单
├── ai_smell_ban_rules.yaml         # 30硬禁词+11模板句+7软警告
├── topic_style_rules.yaml          # 15开头×10语气×8收尾×8句式节奏
├── topic_quality_rules.yaml        # 题目合规检查维度
├── step_rules.yaml                 # 步骤生成规则
├── checklist_rules.yaml            # checklist生成规则
├── diversity_rules.yaml            # 同批次去重规则
├── attachment_quality_rules.yaml   # 附件8维质量评分
└── attachment_rules.yaml           # 附件下载/验证规则
```

#### 模块化拆分：3个单体文件 → 16个模块

**搜索子系统 (backend/search/ — 5个模块)**

| 模块 | 功能 | 来源 |
|------|------|------|
| `query_planner.py` | 5级查询矩阵(30-60条query) | 新建 |
| `search_router.py` | 多源搜索路由(DDGS→浏览器→站内) | 新建 |
| `search_result_ranker.py` | 8维候选打分(权威/标题/摘要/文件/年份/信任/重复/噪音) | 新建 |
| `site_searcher.py` | 站内深度搜索 | 新建 |
| `source_pool_builder.py` | 附件池管理+历史复用 | 新建 |

**附件子系统 (backend/attachments/ — 4个模块)**

| 模块 | 功能 | 来源 |
|------|------|------|
| `attachment_validator.py` | HEAD预检+下载+文件头验证 | 从attachment_generator.py拆出 |
| `attachment_reader.py` | pypdf/BS4/openpyxl深度解析 | 从attachment_generator.py拆出 |
| `document_card_builder.py` | Document Card结构化卡片 | 新建 |
| `attachment_dedup_service.py` | SHA256/SimHash/Jaccard三层去重 | 新建 |

**生成子系统 (backend/generation/ — 4个模块)**

| 模块 | 功能 | 来源 |
|------|------|------|
| `skeleton_generator.py` | 先生成骨架再过质检才写题面 | 新建 |
| `topic_writer.py` | 基于骨架+风格变量+禁区检测写题面 | 从question_generator.py拆出 |
| `step_generator.py` | 5-8步做题步骤生成 | 从question_generator.py拆出 |
| `checklist_generator.py` | 7-9条"是否"checklist生成 | 从question_generator.py拆出 |

**质检守卫子系统 (backend/guards/ — 3个模块)**

| 模块 | 功能 | 来源 |
|------|------|------|
| `ai_smell_detector.py` | 硬禁词+模板句+软警告检测 | 新建 |
| `topic_quality_checker.py` | 题目合规性检查 | 新建 |
| `diversity_guard.py` | 同批次开头/骨架/任务/冲突去重 | 新建 |

### ✨ 功能新增

- **5级查询矩阵**: L1权威中文(30%) → L2站点限定(25%) → L3数据源(25%) → L4竞品案例(10%) → L5英文备用(10%)
- **8维候选打分**: 搜索结果通过阈值机制（权威域名45分/普通.cn 55分/非.cn 70分）
- **Document Card**: 每个附件生成30+字段的结构化卡片（含质量评估/内容摘要/适用判断）
- **三层附件去重**: SHA256完全一致 → SimHash相似 → Jaccard标题相似
- **AI感禁区检测**: 30个硬禁词 + 11个正则模板句 + 7个软警告
- **骨架-写作分离**: 先生成结构化骨架（含风格变量）再过质检才LLM写作
- **15×10×8×8风格引擎**: 开头模式×语气×收尾×句式节奏的随机组合
- **批量多样性守卫**: 开头10字/骨架相似度/任务相似度/冲突相似度多重检测
- **温度随机化**: 每题独立temperature(0.78-0.95)

### 🧪 测试

- 11个自动化测试（`tests/test_core_modules.py`）
- 覆盖：query_planner / search_result_ranker / ai_smell_detector / topic_quality_checker / diversity_guard / document_card_builder / attachment_dedup / attachment_validator / step_generator / checklist_generator / end_to_end_flow

### 🐛 Bug修复

- **checklist dict格式输出**: LLM返回`[{id:1, criteria:...}]`被`vals[0]`取到id值。新增`_extract_checklist_text()`按`check_item > criteria > 指标`优先级提取
- **checklist超9条**: 所有3个规范化分支增加`[:9]`截断
- **步骤双编号**: LLM返回"1. 分析数据"被再次加编号→"1. 1. 分析数据"。增加`re.sub(r'^\d+[\.\、\)）]\s*', '', txt)`清除已有编号
- **旧编号文本残留**: `ast.literal_eval()`兜底解析string形式的dict列表

---

## v3.2 (2026-06-14 ~ 2026-06-15) — 附件内容读取 + 中文优先

### ✨ 功能新增

- **附件内容读取**: `read_attachment_content()` 下载后读取实际PDF/HTML/XLSX内容
  - PDF: pypdf逐页提取
  - HTML: BeautifulSoup提取正文
  - XLSX: openpyxl提取
- **中文附件优先**: 每批最多1个外国附件（`_FOREIGN_ATTACHMENT_COUNT`全局计数器）
- **附件内容质量评估**: `_assess_content_quality()` — 字符数<100判弱附件，导航占比>30%判首页
- **HEAD URL预检**: 下载前验证URL可达性（4xx/5xx自动跳过）
- **真实文件名**: 从Content-Disposition头部或搜索标题提取文件名，替代哈希名
- **L列基于真实内容**: 读取附件后基于实际内容写30字简介，非基于标题猜测
- **下载返回值改为3元组**: `(success, msg, real_filename)`

### 🐛 Bug修复

- **L列占位符"30字左右简介"**: Prompt模板中加入真实示例，增加占位符自动检测+LLM重新生成
- **多附件L列只显示第一个**: `att_content`模板改为遍历所有实际附件；`_fix_attachment_urls()`重建时遍历全部
- **双句号"。。"**: `re.sub(r'。。+', '。', val)` 多处清理
- **附件文件名哈希**: Content-Disposition + 搜索标题提取真实文件名

### 📝 题目生成改进

- 随机风格注入：prompt加入15种开头方式×10种语气×8种收尾
- 自然对话语气：禁止"背景：""任务要求："等板块标签
- 批内去重：开头10字相似度检测

---

## v3.1 (2026-06-12 ~ 2026-06-14) — 附件先行架构 + 全面自检

### 🏗️ 架构变更

```
旧架构: 先出题 → 后找附件（附件可有可无）
新架构: 先搜附件 → 基于附件内容出题（附件先行）
```

**四阶段流水线**:
```
Phase 1: 附件搜索先行 → Phase 2: 场景设计 → Phase 3: 题目生成 → Phase 3.5: 全面自检 → Phase 4: 输出
```

### ✨ 功能新增

- **8大分类域独立搜索**: 每个分类域有专属搜索词、域名白名单、优先来源
- **媒体类域名过滤**: 新闻/公众号/知乎/微博/门户网站等自动跳过
- **纯英文附件降权**: 有中文来源时跳过纯英文行业报告
- **域名去重**: 每批域名不重复记录（`visited_domains.json`）
- **关键词提取**: 从附件内容提取关键词供场景设计使用
- **Phase 3.5全面自检**: LLM驱动的题目/步骤/checklist全面检查
  - 题目检查14条规则
  - 步骤检查3条规则
  - checklist检查4条规则
- **单分析格式**: 一整段自然连接，不用编号分拆子任务
- **产物格式轮换**: UID尾数%6 → DOCX/XLSX/HTML/PPTX/JSON/Markdown

### 📋 质量规则新增（5条）

1. 精准信息查询类/公式计算类任务无法验收
2. 附件不采用媒体类文件
3. Checklist需包括解题思路或答案
4. 减少纯英文类附件
5. 跟时效性无关的题目不强加时间锚点

### 🐛 Bug修复

- 附件链接大量失效 → HEAD预检 + 域名过滤
- 同质化严重 → 8分类域独立搜 + 场景设计随机化
- L列内容空洞 → 从摘要/标题提取关键信息

---

## v3.0 (2026-06-10 ~ 2026-06-12) — 三段式格式 + 自检

### ✨ 功能

- **三段式题目格式**: 场景叙事 + 单一分析任务 + 单一产物要求
- **24列标准化CSV输出**
- **文件夹+飞书双输出**
- **规则自检系统**: `_self_check()` 对生成结果进行规则检查
- **格式化修复**: `_auto_fix()` 自动修复常见问题
- **无附件题支持**: 配比含30%无附件题
- **8大一级类目**: 不可变的分类体系
- **虚构实体禁令**: 只用真实企业或"某头部XX"指代

### 📄 文件

```
pipeline.py              # 主管线
attachment_generator.py  # 附件搜索下载
topic_generator.py       # 场景设计
question_generator.py    # 题目生成+自检
output_formatter.py      # 输出
config.py                # 全部配置(721行)
llm_client.py            # LLM API
feishu_api.py            # 飞书 API
```

---

## 版本对比总结

| 维度 | v3.0 | v3.1 | v3.2 | v3.3 |
|------|------|------|------|------|
| 搜索策略 | 单一搜索词×4结果 | 8分类域专属搜索 | 同v3.1 | 5级查询矩阵30-60条 |
| 候选打分 | 无（先到先得） | 无 | 无 | 8维打分+阈值 |
| 附件验证 | 下载检查 | +媒体过滤 | +HEAD预检+质量评估 | +文件头验证+3层去重 |
| 附件理解 | 仅文件名 | 标题+摘要 | 实际内容读取 | Document Card结构化 |
| 题目生成 | LLM自由发挥 | 三段式格式 | +内容感知+风格注入 | 骨架→写作+AI感检测 |
| 质检 | _self_check规则检查 | +Phase 3.5 LLM全面自检 | 同v3.1 | +AI感禁区+多样性守卫 |
| 配置 | config.py 721行内联 | 同v3.0 | 同v3.0 | 12个YAML文件 |
| 模块 | 4个单体文件 | 同v3.0 | 同v3.0 | 17个模块(backend/) |
| 测试 | 无 | 无 | 无 | 11个自动化测试 |
| 附件配比 | 无约束 | 双5+单2+无3 | 双5+单2+无3 | 同v3.1 |
| 中文优先 | 无 | 降权英文 | 每批≤1外国 | 每批≤1外国 |
| 去同质化 | 无 | 分类域隔离 | +开头10字+风格变量 | +骨架/任务/冲突相似度 |

---

## 已知技术债务（v3.3末尾）

- [ ] DDGS在墙内偶尔超时，需加强浏览器兜底
- [ ] 政府网站PDF链接经常变动，需考虑缓存
- [ ] Content-Disposition不是所有服务器都提供
- [ ] 扫描件PDF无法提取文本但可能是重要文件
- [ ] LLM API超时/500的重试机制待强化
- [ ] 大PDF/大XLSX可能OOM
- [ ] 附件池持久化（SQLite）尚未实现
- [ ] 历史相似度（跨批次去重）尚未接入

---

*最后更新: 2026-06-16*
