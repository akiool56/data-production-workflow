# 原工作流合并说明

> 本文档记录将原独立工作流目录 `C:\Users\31085\Desktop\数据生产工作流`
> 合并到当前展示项目主仓的过程。

---

## 合并信息

| 项目 | 值 |
|------|-----|
| **原工作流来源路径** | `C:\Users\31085\Desktop\数据生产工作流` |
| **合并目标路径** | `packages/data-production-workflow/` |
| **合并时间** | 2026-06-19 |
| **Iteration** | 14 |
| **Git Tag** | `workflow-merge-iteration14` |
| **合并前Tag** | `before-workflow-merge-iteration14` |

## 合并策略

1. **原工作流能力保留** — 所有 Python 脚本、后端模块、配置、测试完整复制
2. **当前展示项目是唯一主仓库** — 后续所有开发在此进行
3. **原目录短期保留为外部备份** — 不删除，但不再作为开发目标
4. **后续开发优先在主仓 packages/data-production-workflow/ 内进行**
5. **合并前 Git tag (`before-workflow-merge-iteration14`) 可用于回滚**

## 被合并的文件

### 根目录脚本（复制到 packages/data-production-workflow/）

```
attachment_generator.py    # 附件搜索/下载（兼容层）
batch_expand_fast.py       # 附件池批量扩展
build_history.py           # 历史构建工具
categorize_pool.py         # 附件池分类
cleanup_pool.py            # 附件池清理
config.py                  # 配置（路径已改为动态推导）
expand_pool.py             # 池扩展
expand_pool_v4.py          # 池扩展v4
expand_pool_v5.py          # 池扩展v5
feishu_api.py              # 飞书API
final_push.py              # 飞书推送
find_base_token.py         # 飞书token查找
fix_products.py            # 产品修复
fix_summaries.py           # 摘要修复
gen_attachments.py         # 附件生成（旧版）
gen_batch_1.py             # 批次生成1
gen_batch_2.py             # 批次生成2
gen_csv_excel.py           # CSV/Excel生成
gen_question.py            # 题目生成（旧版）
generate_remaining_json.py # JSON生成
llm_client.py              # LLM客户端
output_formatter.py        # 输出格式化
pipeline.py                # 主流水线
pipeline_L1.py             # L1专属管线
pool_manager_v6.py         # 池管理器v6
production.py              # 生产运行脚本（旧版）
question_generator.py      # 题目生成
refresh_output.py          # 输出刷新
test_feishu.py             # 飞书测试
topic_generator.py         # 场景设计
```

### 模块目录

```
backend/                    # 后端模块（完整）
  search/                   #   搜索子系统（5模块）
  attachments/              #   附件子系统（4模块）
  generation/               #   生成子系统（含L2专用）
  guards/                   #   质检守卫子系统
  workflows/                #   工作流路由 + L2工作流

config/                     # YAML配置（24文件）
tests/                      # 自动化测试（11测试）
tools/                      # 工具脚本（9脚本）
utils/                      # 工具模块
```

### 文档

```
CHANGELOG.md                # 更新日志
CLAUDE.md                   # Claude配置
项目手册.md                  # 项目手册
.mcp.json                   # MCP服务配置
visited_domains.json        # 域名去重数据库
```

## 被排除的文件

| 文件/目录 | 排除原因 |
|-----------|----------|
| `.env` | 不存在于原目录 |
| `.venv/` | 虚拟环境，不提交 |
| `__pycache__/` | Python缓存 |
| `attachments_pool/` | 运行时附件缓存，不提交 |
| `output/` | 运行时产物，指向 `data/outputs/` |
| `logs/` | 运行时日志，指向 `data/logs/` |
| `temp_downloads/` | 临时下载 |
| `.pytest_cache/` | 测试缓存 |
| `data/` | 原目录的 data/ 内容为历史运行产物 |
| `logsrun_0611.log` | 历史日志文件 |
| `.claude/` | Claude本地配置 |

## 路径修复

原 `config.py` 有硬编码路径：

```python
# 旧（硬编码）:
BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# 新（动态推导 + 环境变量覆盖）:
PACKAGE_ROOT = os.path.dirname(os.path.abspath(__file__))  # 指向自身
WORKFLOW_ROOT = os.environ.get("PROJECT_ROOT", os.path.dirname(PACKAGE_ROOT))  # 项目根
OUTPUT_ROOT = os.environ.get("OUTPUT_ROOT", os.path.join(WORKFLOW_ROOT, "data"))  # 产物根
```

环境变量支持：
- `PROJECT_ROOT` — 项目根目录
- `OUTPUT_ROOT` — 产物输出根目录
- `ATTACHMENTS_DIR` — 附件缓存目录
- `LOGS_DIR` — 日志目录
- `AGNES_API_KEY`, `DEEPSEEK_API_KEY` — API密钥（环境变量覆盖硬编码默认值）

## 如何从原目录同步改动

> **推荐：后续直接在 `packages/data-production-workflow/` 内开发。**
> 原目录 `C:\Users\31085\Desktop\数据生产工作流` 仅作为备份。

如需从原目录同步改动，请使用过渡工具：

```bash
python tools/sync_from_dev.py --dry-run   # 先预览变更
python tools/sync_from_dev.py             # 执行同步
```

同步保护规则（sync_from_dev.py 会自动跳过）：
- ❌ 不会覆盖 `config.py`（保持路径配置独立）
- ❌ 不会覆盖 `run_pipeline.py`（根目录统一入口）
- ❌ 不会覆盖 `data/`（运行时数据）
- ❌ 不会覆盖 `evidenceflow-studio/`（Web展示平台）
- ❌ 不会覆盖 `.git/`
- ❌ 不会复制 `.env`

## 合并后项目结构

```
面向垂域大模型工作流展示/                    # ← 统一主仓库
├── run_pipeline.py                        # 统一生产入口
├── packages/
│   └── data-production-workflow/          # ← 原工作流核心代码
│       ├── pipeline.py
│       ├── config.py
│       ├── backend/
│       ├── config/
│       └── ...
├── services/
│   └── pipeline_adapter/                  # ← Pipeline Adapter
│       ├── workflow_loader.py             #   模块加载
│       ├── production_runner.py           #   统一运行
│       └── schema_mapper.py               #   Schema映射
├── evidenceflow-studio/                   # ← Web展示平台
├── data/
│   ├── outputs/
│   ├── batch_logs/
│   ├── search_logs/
│   └── source_pool/
├── config/                                # ← 项目级YAML配置
│   ├── production_smoke_l1.yaml
│   └── ...
├── docs/
├── tools/
│   └── sync_from_dev.py                   # 过渡同步工具
└── tests/
```

## 回滚说明

如需回滚到此合并操作之前：

```bash
git checkout before-workflow-merge-iteration14
```

此 tag 包含了合并前最后一版（Iteration 13 完成状态）。
