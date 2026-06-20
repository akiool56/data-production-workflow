# 面向垂域大模型工作流展示 (Data Production Workflow)

> **数据生产流水线 v3.3** — 为 LLM 评测生成高难度垂域（专业领域）分析型题目的自动化生产流水线 + Web 展示平台。
>
> **EvidenceFlow Studio Iteration 12+** — AI 训练数据生产的 LLM-first Agent 工作流平台。

[![MIT License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/)
[![Next.js](https://img.shields.io/badge/Next.js-14-black)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-teal)](https://fastapi.tiangolo.com/)

---

## 📋 目录

- [项目简介](#-项目简介)
- [核心特性](#-核心特性)
- [系统架构](#-系统架构)
- [快速开始](#-快速开始)
- [使用方式](#-使用方式)
- [运行测试](#-运行测试)
- [致开发者](#-致开发者)
- [许可证](#-许可证)

---

## 💡 项目简介

本项目是一套 **面向垂直领域大模型评测的数据生产工作流平台**，由两大部分组成：

1. **数据生产流水线** — 自动化地为 LLM 评估生成高质量、高难度的垂域分析型题目，包含完整的搜索→场景设计→题目生成→质量自检→输出的全流程。支持 L1 探索型和 L2 流程型两种模式。
2. **EvidenceFlow Studio** — 基于 Next.js + FastAPI 的 Web 展示平台，可视化呈现生产流水线的运行过程和结果。

本项目的定位：
- 为 **LLM 评测** 提供高质量的专业领域测试题目（非标准 QA，而是真实工作场景中的分析型任务）
- 覆盖 **9 大分类域**（互联网、科技、游戏、品牌、投资、金融、教育、法律、地产）
- 通过 **附件先行 + 多轮自检** 确保题目内容的真实性与高质量

---

## ✨ 核心特性

### 数据生产流水线

| 特性 | 说明 |
|------|------|
| 🔍 **智能搜索** | 5 级查询矩阵（30-60 条 query/主题），多源搜索 + 8 维候选评分 |
| 📎 **附件预处理** | 真实下载 → 文件头验证 → pypdf/BS4/openpyxl 深度解析 → SHA256/SimHash/Jaccard 三层去重 |
| 🎯 **场景设计** | 基于真实附件内容（Document Card）设计分析场景，15 种开头 × 10 种语气 × 8 种收尾风格轮换 |
| ✍️ **题目生成** | 骨架生成 → 题面写作 → 做题步骤 → 打分 checklist，温度随机化（0.78-0.95） |
| 🔬 **全面自检** | AI 感检测（30 硬禁词 + 11 模板句 + 7 软警告）+ 14 条质量规则 + 多样性守卫 |
| 📦 **标准化输出** | 24 列 CSV + 独立产物目录 + 飞书导入格式 |
| 🔁 **双模式** | L1 探索型（0-3 附件，5-8 步）和 L2 流程型（4-8 附件，5-9 步）|

### EvidenceFlow Studio

- **Agent Studio** — 交互式工作流展示，4 种预设演示场景
- **Workflow Studio** — Pipeline 可视化，实时节点状态
- **Production Runs** — 真实生产运行记录查询与详情查看
- **主题切换** — 亮色/暗色模式支持

---

## 🏗 系统架构

### 四阶段流水线

```
Phase 1: 附件搜索先行
  9 大分类域 → 5 级查询矩阵(30-60 条 query) → 多源搜索
  → 8 维打分 → 下载验证 → 三层去重 → Document Card

Phase 2: 场景设计
  Document Card + 风格变量注入 → 场景骨架

Phase 3: 题目生成
  骨架 → 题面写作 → 做题步骤 → 打分 checklist
  （温度随机化 0.78-0.95）

Phase 3.5: 全面自检
  AI 感检测 → 质量检查 → 去重检测 → 格式规范化 → URL 修复

Phase 4: 输出
  24 列 CSV + 独立产物目录 + Production Run Report
```

### 项目目录结构

```
├── run_pipeline.py                        # 统一生产入口
├── services/
│   └── pipeline_adapter/                  # Pipeline Adapter（统一加载/运行/Schema映射）
│       ├── workflow_loader.py
│       ├── production_runner.py
│       └── schema_mapper.py
├── packages/
│   └── data-production-workflow/          # 核心流水线代码
│       ├── pipeline.py                    # 流水线主入口
│       ├── config.py                      # 配置（动态路径）
│       ├── backend/                       # 模块化后端
│       │   ├── search/                    # 搜索子系统（query_planner / search_router / ranker）
│       │   ├── attachments/               # 附件子系统（validator / reader / dedup / document_card）
│       │   ├── generation/                # 生成子系统（skeleton / topic / step / checklist / product）
│       │   ├── guards/                    # 质检守卫（AI 感检测 / 质量 / 多样性 / L2 守卫）
│       │   └── workflows/                 # 工作流路由 + L2 流程型工作流
│       ├── topic_generator.py
│       ├── question_generator.py
│       ├── output_formatter.py
│       ├── config/                        # YAML 配置（12个配置文件）
│       ├── tests/                         # 自动化测试
│       └── tools/                         # 工具脚本
├── evidenceflow-studio/                   # Web 展示平台 (Next.js + FastAPI)
├── config/                                # 项目级 YAML 配置
├── data/                                  # 生产数据目录（outputs / batch_logs / search_logs / source_pool）
├── docs/                                  # 文档
├── tests/                                 # 项目级测试
└── tools/                                 # 工具脚本
```

### 9 大分类域

| # | 领域 |
|---|------|
| 1 | 互联网与平台业务 |
| 2 | 科技软件与 AI 工作流 |
| 3 | 游戏与互动内容 |
| 4 | 品牌市场与电商零售 |
| 5 | 投资战略、专业服务与企业经营 |
| 6 | 金融服务与财富投研 |
| 7 | 教育科研与生命科学 |
| 8 | 法律、政务与公共服务 |
| 9 | 房地产与大宗资产 |

### L1 vs L2 双模式

| 维度 | L1 探索型 | L2 流程型 |
|------|-----------|-----------|
| 定位 | 快速检索、理解、汇总、初步判断 | AI 嵌入真实业务流程，完成可交付底稿 |
| 附件 | 0-3 个 | 4-8 个 |
| 步骤 | 5-8 步 | 5-9 步 |
| Checklist | 7-9 条 | 7-10 条 |
| 题面 | 200-500 字，可模糊 | 产物必须明确具体 |
| 人类耗时 | 4-8 h | 8-24 h |
| 专家年限 | 3-5 年 | 5-8 年 |

---

## 🚀 快速开始

### 环境要求

- **Python 3.10+**
- **Node.js 18+**（EvidenceFlow Studio 需要）
- 网络环境：部分搜索源需要科学上网

### 安装

```bash
# 克隆仓库
git clone https://github.com/<你的用户名>/data-production-workflow.git
cd data-production-workflow

# Python 依赖（流水线核心）
cd packages/data-production-workflow
pip install -r requirements.txt  # 或手动安装：pypdf2, openpyxl, beautifulsoup4, requests, pyyaml 等

# Node 依赖（Web 展示平台）
cd ../../evidenceflow-studio/apps/web
npm install
```

### 基础配置

1. **配置 API Key** — 编辑 `packages/data-production-workflow/config.py`，填入你的 LLM API Key（支持 OpenAI / Anthropic / 兼容 API）
2. **（可选）** 编辑 `config/production_smoke_l1.yaml` 调整 batch_size 等参数

### 快速验证（烟雾测试）

```bash
# L1 烟雾测试（推荐首次验证）
python run_pipeline.py --config config/production_smoke_l1.yaml

# L2 烟雾测试
python run_pipeline.py --config config/production_smoke_l2.yaml
```

### 启动 Web 展示平台

**方式 1：一键启动（推荐）**
```bash
# Windows: 双击 start_studio.bat
# 或在项目根目录执行：
./start_studio.bat
```

**方式 2：手动分别启动**
```bash
# 终端 1 - 后端 (FastAPI)
cd evidenceflow-studio/apps/api
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 终端 2 - 前端 (Next.js)
cd evidenceflow-studio/apps/web
npm run dev --port 3000
```

**方式 3：Docker Compose**
```bash
cd evidenceflow-studio
docker compose up -d
```

| 服务 | 地址 | 说明 |
|------|------|------|
| 前端 | http://localhost:3000 | Next.js UI |
| 后端 | http://localhost:8000 | FastAPI |
| API 文档 | http://localhost:8000/docs | Swagger UI |

---

## 🎯 使用方式

### 命令行参数

```bash
# 使用配置文件运行
python run_pipeline.py --config config/production_smoke_l1.yaml

# 带参数覆盖
python run_pipeline.py --mode l1 --batch-size 3 --batch "L1批次_MMDD" --seed 42

# L2 模式
python run_pipeline.py --mode l2 --batch-size 1 --seed 44

# 查看可用配置
python run_pipeline.py --list-config

# 查看版本
python run_pipeline.py --version
```

### 退出码说明

| 退出码 | 含义 |
|--------|------|
| 0 | 全部成功 |
| 1 | 部分成功（至少 1 题成功） |
| 2 | 全部失败 / 配置错误 |

### 输出产物

运行后产物分布在以下目录：

```
data/outputs/<batch_name>/
  ├── <分类>_<UID>/
  │   ├── 题目信息.md
  │   ├── 题目数据.json
  │   └── attachments/           # 下载的附件原件
  ├── <batch_name>_飞书导入.csv   # 24 列标准化 CSV
  ├── <batch_name>_完整数据.json  # 完整 JSON 数据
  └── <batch_name>_批次汇总.md    # 批次摘要

data/batch_logs/
  └── production_run_<timestamp>.md    # 【核心】生产运行报告
  └── production_run_<timestamp>.json
```

### Production Run Report

每次运行自动生成，包含 8 大类 23 项指标：

1. **基本信息** — run_id, 起止时间, 耗时, 模式
2. **生产概览** — 计划/成功/失败数, 成功率
3. **搜索统计** — 查询数, 成功率, 候选来源数
4. **附件统计** — 下载/解析成功率, 被拒绝附件列表
5. **题目生成统计** — 场景设计/题面生成成功数
6. **质量检测** — AI 感检测/内容质量/多样性/全面自检结果
7. **输出文件** — 所有产物路径
8. **错误摘要** — 异常记录（error_type/stage/suggested_fix）

---

## 🧪 运行测试

```bash
# 流水线核心模块测试（11 个）
cd packages/data-production-workflow
python -m pytest tests/test_core_modules.py -v

# L2 烟雾测试（11 个）
python -m pytest tests/test_l2_smoke.py -v

# 从项目根目录
cd ../..
python -m pytest packages/data-production-workflow/tests/ -v

# 全部测试预期：47 passed, 2 xfailed
```

---

## 🤝 致开发者

感谢你关注这个项目！以下是一些你可能想知道的信息：

### 项目背景

本项目的初衷是解决 LLM 评测中**高质量垂域题目供给不足**的问题。标准的通用 QA 数据集无法有效评估大模型在专业领域（金融分析、政策研究、商业决策等）的真实能力。我们通过 **"附件先行 + 多轮质检"** 的工作流设计，确保每道题目都基于真实资料、面向真实场景、产出可评估的结果。

### 如何贡献

我们欢迎任何形式的贡献！

- **报告 Bug** — 提交 Issue 描述问题、复现步骤和环境
- **提交 PR** — Fork 本仓库，在 `main` 分支上提交变更
- **功能建议** — 提交 Issue 标记为 `enhancement`
- **文档改进** — 错别字、翻译、补充示例都欢迎

### 开发指引

```bash
# 主要开发目录在 packages/data-production-workflow/
# 推荐在该目录内直接修改代码
# 修改后 run_pipeline.py 会自动加载最新版本
```

### 未来方向

- [ ] batch_size 5-10 稳定性上限验证
- [ ] 证据评分 (Evidence Scoring) 接入
- [ ] OCR 接入扫描件 PDF 文字提取
- [ ] 附件池持久化 (SQLite)
- [ ] 跨批次去重（历史相似度检测）
- [ ] 更多产物格式支持

### 联系方式

项目作者：**陈嘉豪**

如有任何问题、建议或合作意向，欢迎联系：

📧 **3108547812@qq.com**

---

## 📄 许可证

本项目采用 **MIT License** 开源 — 详见 [LICENSE](LICENSE) 文件。

你可以自由地使用、修改、分发本代码，包括用于商业目的，但需保留原始版权声明。

---

*为 LLM 评测，生产更真实、更难、更有价值的垂域题目。*
