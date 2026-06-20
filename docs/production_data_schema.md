# 生产数据 Schema 规范

> 定义生产流水线各产出的标准化 JSON Schema。
> Studio 和外部消费者只读取 schema_mapper 标准化后的字段。

---

## 1. Production Run Report Schema

**文件路径**: `data/batch_logs/production_run_{run_id}.json`

```json
{
  "run_id": "20260619_102946_l1_1题",
  "started_at": "2026-06-19 10:29:46",
  "completed_at": "2026-06-19 10:32:34",
  "duration_seconds": 167.3,
  "mode": "l1",
  "batch_name": "L1首跑_0619",
  "batch_size": 1,
  "succeeded": 1,
  "failed": 0,
  "success_rate": 100.0,
  "exit_code": 0,
  "seed": 42,
  "config_path": "production_smoke_l1.yaml",
  "errors": [
    {
      "stage": "search",
      "error_type": "ddgs_timeout",
      "error_message": "SSL handshake timed out",
      "input_summary": "cat=品牌市场与电商零售",
      "retry_count": 1,
      "recoverable": true,
      "suggested_fix": "浏览器兜底已处理"
    }
  ],
  "attachments": {
    "target": 2,
    "download_attempts": 2,
    "download_successes": 2,
    "download_success_rate": 100.0,
    "rejected": [
      {"url": "https://...", "reason": "下载失败: URL不可达"}
    ]
  },
  "quality": {
    "ai_smell_checked": 1,
    "ai_smell_passed": 1,
    "quality_checked": 1,
    "quality_passed": 0,
    "self_checked": 1,
    "self_check_passed": 1,
    "ai_smell_detail": "所有题目均通过AI感检测。"
  },
  "outputs": {
    "output_dir": "C:/.../data/outputs/L1首跑_0619",
    "csv_path": "C:/.../data/outputs/L1首跑_0619/L1首跑_0619_飞书导入.csv",
    "json_path": "C:/.../data/outputs/L1首跑_0619/L1首跑_0619_完整数据.json",
    "summary_path": "C:/.../data/outputs/L1首跑_0619/L1首跑_0619_批次汇总.md",
    "search_log_dir": "C:/.../data/search_logs",
    "source_pool_dir": "C:/.../data/source_pool"
  }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `run_id` | string | 运行唯一标识 |
| `started_at` | string | 启动时间 |
| `completed_at` | string | 完成时间 |
| `duration_seconds` | float | 运行耗时 |
| `mode` | string | `l1` 或 `l2` |
| `succeeded` | int | 成功题数 |
| `failed` | int | 失败题数 |
| `success_rate` | float | 0-100 |
| `exit_code` | int | 0=全部成功, 1=部分失败, 2=全部失败 |
| `errors[]` | list | 错误详情列表 |
| `attachments` | object | 附件统计 |
| `quality` | object | 质量检测统计 |
| `outputs` | object | 产物路径 |

---

## 2. Task Data Schema（单题数据）

**文件路径**: `data/outputs/{batch_name}/{task_folder}/题目数据.json`

24个标准化字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `uid` | string | 题目ID `陈嘉豪_MMDD_NNN` |
| `题目` | string | 题面（200-500字，自然语言） |
| `任务类型` | string | `L1探索型` 或 `L2流程型` |
| `题目领域一级目录` | string | 9大一级类目之一 |
| `题目领域二级目录` | string | 二级分类 |
| `题目领域三级目录` | string | 三级分类 |
| `任务概括` | string | 任务一句话概括 |
| `出题人的工作年限` | string | `3-5年` 或 `5-8年` |
| `人类所需完成时间` | string | 预期耗时 |
| `相关附件` | string | 附件文件名列表 |
| `附件格式标签` | string | 格式标识 (pdf/xlsx/docx...) |
| `附件内容（总结概括）` | string | 附件简介（30字+来源+URL） |
| `产物格式标签` | string | DOCX/Word, XLSX/Excel... |
| `产物内容（总结概括）` | string | 产物要求描述 |
| `做题关键步骤` | string | 5-8步，编号列表 |
| `打分checklist` | string | 7-9条，是否开头 |
| `标注专家姓名` | string | 标注者 |
| `内部质检` | string | 质检结果 |
| `原因` | string | 不合格原因 |
| `质检员` | string | 质检员 |
| `是否修改` | string | 修改标记 |
| `是否提交` | string | 提交标记 |
| `日期` | string | 日期 |
| `标注人员` | string | 标注人员 |

---

## 3. Search Log Schema

**文件路径**: `data/search_logs/search_log_{run_id}.json`

```json
{
  "run_id": "20260619_102946_l1_1题",
  "mode": "l1",
  "batch_name": "L1首跑_0619",
  "executed_at": "2026-06-19T10:32:34",
  "total_queries": 10,
  "target_attachments": 2,
  "download_attempts": 2,
  "download_successes": 2,
  "queries": ["内容电商 直播电商 市场分析 site:com.cn site:gov.cn... (pdf)"],
  "sources_tried": ["ddgs", "browser", "site_search"]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `run_id` | string | 关联的运行ID |
| `mode` | string | 运行模式 |
| `executed_at` | string | ISO时间戳 |
| `total_queries` | int | 生成的查询总数 |
| `target_attachments` | int | 目标附件数 |
| `download_attempts` | int | 下载尝试数 |
| `download_successes` | int | 下载成功数 |
| `queries` | list[str] | 实际执行的查询（可选） |
| `sources_tried` | list[str] | 尝试的搜索源（可选） |

---

## 4. Source Pool Schema

**文件路径**: `data/source_pool/source_pool_{run_id}.json`

```json
{
  "run_id": "20260619_102946_l1_1题",
  "batch": "L1首跑_0619",
  "created_at": "2026-06-19T10:32:34",
  "entries": [
    {
      "url": "https://paper.people.com.cn/...",
      "domain": "paper.people.com.cn",
      "filename": "PDF 《2025直播电商行业发展白皮书》发布.pdf",
      "source": "browser_fallback",
      "score": 85,
      "status": "downloaded",
      "file_size_bytes": 245000
    }
  ]
}
```

---

## 5. Quality Report Schema

```json
{
  "run_id": "20260619_102946_l1_1题",
  "checks": {
    "ai_smell": {"total": 1, "passed": 1, "warnings": []},
    "content_quality": {"total": 1, "passed": 0, "details": "type mismatch"},
    "diversity": {"total": 0, "passed": 0},
    "self_check": {"total": 1, "passed": 1, "auto_fixes": 2}
  }
}
```

---

## 6. Error Schema

```json
{
  "stage": "search",
  "error_type": "ddgs_timeout",
  "error_message": "SSL handshake timed out",
  "input_summary": "cat=品牌市场与电商零售",
  "retry_count": 1,
  "recoverable": true,
  "suggested_fix": "浏览器兜底已处理"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `stage` | string | 错误发生阶段 |
| `error_type` | string | 错误类型分类 |
| `error_message` | string | 错误描述（可读） |
| `input_summary` | string | 输入摘要（便于定位） |
| `retry_count` | int | 已重试次数 |
| `recoverable` | bool | 后续是否可恢复 |
| `suggested_fix` | string | 修复建议 |

---

## 7. Task Result Schema（逐任务结果）

**字段**（在 `run_data.task_results[]` 中）:

| 字段 | 类型 | 说明 |
|------|------|------|
| `task_id` | string | 题目ID (陈嘉豪_MMDD_NNN) |
| `category` | string | 分类域 |
| `status` | string | `succeeded` / `failed` |
| `task_title` | string | 任务标题摘要 |
| `used_attachment_count` | int | 使用的附件数 |
| `rejected_attachment_count` | int | 被拒绝附件数 |
| `attachment_paths` | list[str] | 附件文件名列表 |
| `quality_result` | bool | 内容质量检测是否通过 |
| `ai_smell_result` | bool | AI感检测是否通过 |
| `self_check_result` | bool | 全面自检是否通过 |
| `errors` | list[ErrorSchema] | 该任务的错误列表 |

## 8. Error Schema（错误结构）

```json
{
  "stage": "search",
  "error_type": "ddgs_timeout",
  "error_message": "SSL handshake timed out",
  "input_summary": "cat=品牌市场与电商零售",
  "retry_count": 1,
  "recoverable": true,
  "suggested_fix": "浏览器兜底已处理"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `stage` | string | 错误发生阶段 (startup/search/topic_design/question_generation/self_check/export) |
| `error_type` | string | 错误类型分类 |
| `error_message` | string | 错误描述 |
| `input_summary` | string | 输入摘要 |
| `retry_count` | int | 重试次数 |
| `recoverable` | bool | 是否可恢复 |
| `suggested_fix` | string | 修复建议 |

## 9. L2 Task Data Schema（L2单题数据额外字段）

当 `任务类型` 为 `L2流程型` 时，除24个标准化字段外，L2 还强制要求以下字段必须非空：

| 字段 | 说明 | 强制 |
|------|------|------|
| `题目` | 题面（≥200字） | ✅ |
| `任务概括` | 核心任务一句话概括 | ✅ |
| `产物内容（总结概括）` | 具体的可交付产物描述 | ✅ |
| `做题关键步骤` | 5-10步 | ✅ |
| `打分checklist` | 7-10条"是否"开头 | ✅ |

### 9.1 L2 Failure Stage Schema

当 L2 运行失败时，报告中必须包含 `l2_failure_stages` 数组：

```json
{
  "l2_failure_stages": [
    {
      "stage": "l2_topic_generation",
      "error_type": "llm_failure",
      "error_message": "LLM返回空结果，已重试3次",
      "traceback_summary": "RuntimeError: L2题目生成LLM调用失败",
      "input_summary": "uid=陈嘉豪_0619_001, cat=互联网与平台业务",
      "suggested_fix": "检查LLM API连接和配额",
      "blocking": true
    }
  ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `stage` | string | 失败阶段 |
| `error_type` | string | 错误类型分类 |
| `error_message` | string | 可读错误描述 |
| `traceback_summary` | string | traceback摘要 |
| `input_summary` | string | 输入摘要 |
| `suggested_fix` | string | 修复建议 |
| `blocking` | bool | 是否阻断性失败 |

### 9.2 L2 Task Result Schema（增强）

当 mode 为 l2 时，task_result 中增加以下字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `l2_task_type` | string | L2任务类型（如 L2流程型） |
| `output_format` | string | 产物格式 (DOCX/Word, XLSX/Excel...) |
| `step_count` | int | 做题步骤数量 |
| `checklist_count` | int | 打分checklist数量 |
| `attachment_count` | int | 附件数量 |
| `self_check_status` | string | passed / missing_fields / failed |
| `missing_required_fields` | list[str] | 缺失的L2必填字段列表 |

### 9.3 L2 Export Result Schema

```json
{
  "mode": "l2",
  "output_format": "DOCX/Word",
  "step_count": 8,
  "checklist_count": 9,
  "attachment_count": 4,
  "self_check_status": "passed",
  "missing_required_fields": [],
  "l2_failure_stage": null
}
```

## 10. Quality Result Schema

```json
{
  "ai_smell": {
    "total": 3,
    "passed": 2,
    "warnings": ["陈嘉豪_0619_003: [HARD] 硬禁词: '最后'"]
  },
  "content_quality": {
    "total": 3,
    "passed": 3,
    "failures": []
  },
  "self_check": {
    "total": 3,
    "passed": 3,
    "auto_fixes": 3,
    "details": "每题均有自检修复"
  }
}
```

## 11. AI Smell Result Schema

`detect_ai_smell()` 返回结构 (v3.3+, Iteration 15):

```json
{
  "has_ai_smell": true,
  "issues": ["[HARD] 硬禁词: '最后'"],
  "warnings": [],
  "all_issues": ["[HARD] 硬禁词: '最后'"],
  "score": 20.0,
  "severity": "fail"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `has_ai_smell` | bool | 是否检测到AI感 |
| `issues` | list[str] | 硬禁词+模板句命中列表 |
| `warnings` | list[str] | 软警告命中列表 |
| `all_issues` | list[str] | issues + warnings 合并 |
| `score` | float | 违规密度分数 (0-100) |
| `severity` | string | `pass` / `warning` / `fail` |

**兼容性**: 旧式 `tuple[bool, list]` 可通过 `normalize_ai_smell_result()` 转换。

## 12. Self Check Result Schema

```json
{
  "passed": true,
  "auto_fixes": 2,
  "fixed_fields": ["题目", "做题关键步骤"],
  "report_snippet": "[FIX] 修复了2个问题..."
}
```

## 13. Search Log Schema（增强版）

```json
{
  "run_id": "20260619_114558_l1_3题",
  "mode": "l1",
  "batch_name": "L1批量_0619",
  "executed_at": "2026-06-19T11:49:24",
  "total_queries": 30,
  "target_attachments": 6,
  "download_attempts": 6,
  "download_successes": 6,
  "search_engines_used": ["duckduckgo", "browser_fallback", "site_search"],
  "domain_diversity": ["moe.gov.cn", "i618.com.cn", "jinmao.com.cn", "gffunds.com.cn"]
}
```

## 14. Source Pool Schema（增强版）

```json
{
  "run_id": "20260619_114558_l1_3题",
  "batch": "L1批量_0619",
  "created_at": "2026-06-19T11:49:24",
  "total_sources": 6,
  "unique_domains": 4,
  "entries": [
    {
      "domain": "moe.gov.cn",
      "source_type": "government",
      "filename": "gz.moe.gov.cn.pdf",
      "status": "downloaded"
    }
  ]
}
```

---

## 标准化路径

`schema_mapper.py` 中的 `map_run_data_to_schema()` 负责将内部 `run_data` dict 
映射为上述标准化结构。Studio 和外部消费者只读取标准化后的字段。
