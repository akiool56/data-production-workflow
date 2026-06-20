#!/usr/bin/env python3
"""
【过渡同步工具】从原开发目录同步改动到主仓库。

⚠️ 重要: 此工具是过渡方案。推荐后续直接在主仓的
   packages/data-production-workflow/ 内开发。

用法:
    python tools/sync_from_dev.py --dry-run      # 预览变更（推荐先运行）
    python tools/sync_from_dev.py                # 执行同步
    python tools/sync_from_dev.py --help         # 查看帮助
"""
import os
import sys
import shutil
import argparse
import glob
from datetime import datetime

DEV_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
SHOWCASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST_DIR = os.path.join(SHOWCASE_DIR, "packages", "data-production-workflow")

# ============================================================
# 保护清单 — 以下文件/目录永远不会被覆盖
# ============================================================
PROTECTED_PATHS = [
    "config.py",                    # 路径配置独立，不可覆盖
    "run_pipeline.py",              # 根目录统一入口
    "data/",                        # 运行时数据
    "evidenceflow-studio/",         # Web展示平台
    ".git/",                        # Git元数据
    "packages/",                    # 包目录
    "services/",                    # 服务层
    "docs/",                        # 文档
]

# ============================================================
# 需要同步的核心文件（相对于 DEST_DIR）
# ============================================================
SYNC_PATTERNS = [
    "*.py",                          # 所有Python脚本
    "backend/**/*.py",               # 后端模块
    "config/*.yaml",                 # YAML配置
    "config/*.yml",                  # YML配置
    "tests/*.py",                    # 测试
    "tools/*.py",                    # 工具脚本
    "utils/*.py",                    # 工具模块
    "*.md",                          # Markdown文档
    "*.json",                        # JSON配置
    "*.txt",                         # 文本文件
]


def is_protected(rel_path: str) -> bool:
    """检查路径是否受保护"""
    for p in PROTECTED_PATHS:
        if rel_path.startswith(p):
            return True
    return False


def should_sync(filename: str) -> bool:
    """检查文件是否在同步范围内"""
    if filename.endswith('.pyc'):
        return False
    if filename.startswith('__pycache__'):
        return False
    if filename.startswith('.pytest_cache'):
        return False
    if filename.startswith('.env'):
        return False
    if filename.startswith('.venv'):
        return False
    return True


def get_sync_candidates() -> list:
    """获取需要同步的文件候选列表"""
    candidates = []

    for pattern in SYNC_PATTERNS:
        # 先搜源目录
        src_pattern = os.path.join(DEV_DIR, pattern)
        for f in glob.glob(src_pattern, recursive=True):
            if not os.path.isfile(f):
                continue

            rel = os.path.relpath(f, DEV_DIR)
            normalized_rel = rel.replace('\\', '/')

            if not should_sync(normalized_rel):
                continue
            if is_protected(normalized_rel):
                continue

            dst = os.path.join(DEST_DIR, normalized_rel)

            candidates.append({
                'src': f,
                'dst': dst,
                'rel': normalized_rel,
            })

    return candidates


def sync(dry_run: bool = False, backup: bool = True):
    """执行同步"""
    print("=" * 60)
    print(f"  过渡同步工具")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  源: {DEV_DIR}")
    print(f"  目标: {DEST_DIR}")
    print(f"  模式: {'🔍 DRY RUN (预览)' if dry_run else '▶ 执行'}")
    print("=" * 60)

    if not os.path.exists(DEV_DIR):
        print(f"\n  [ERROR] 源目录不存在: {DEV_DIR}")
        print(f"  此工具用于从原开发目录同步改动。")
        print(f"  推荐方式：直接在 {DEST_DIR} 内开发。")
        sys.exit(1)

    if not os.path.exists(DEST_DIR):
        print(f"\n  [ERROR] 目标目录不存在: {DEST_DIR}")
        sys.exit(1)

    candidates = get_sync_candidates()
    if not candidates:
        print("\n  没有找到需要同步的文件。")
        return

    # 分析变更
    new_files = []
    modified_files = []
    unchanged_files = []

    for c in candidates:
        if not os.path.exists(c['dst']):
            new_files.append(c)
        else:
            src_mtime = os.path.getmtime(c['src'])
            dst_mtime = os.path.getmtime(c['dst'])
            if src_mtime > dst_mtime:
                modified_files.append(c)
            else:
                unchanged_files.append(c)

    # 打印摘要
    print(f"\n  文件变更摘要:")
    print(f"    🔵 新增: {len(new_files)}")
    print(f"    🟡 修改: {len(modified_files)}")
    print(f"    ⚪ 无变化: {len(unchanged_files)}")

    if new_files:
        print(f"\n  新增文件:")
        for c in new_files:
            print(f"    + {c['rel']}")

    if modified_files:
        print(f"\n  修改文件:")
        for c in modified_files:
            src_size = os.path.getsize(c['src'])
            dst_size = os.path.getsize(c['dst'])
            print(f"    M {c['rel']} ({src_size} bytes → {dst_size} bytes)")

    # 保护清单展示
    print(f"\n  保护规则生效:")
    for p in PROTECTED_PATHS:
        print(f"    🔒 不会覆盖: {p}")

    # DRY RUN 模式
    if dry_run:
        print(f"\n  [DRY RUN] 未执行任何操作。使用 python tools/sync_from_dev.py 执行同步。")
        return

    # 备份
    if backup and (new_files or modified_files):
        backup_dir = os.path.join(SHOWCASE_DIR, "data", "sync_backups",
                                  datetime.now().strftime("%Y%m%d_%H%M%S"))
        os.makedirs(backup_dir, exist_ok=True)

        for c in modified_files:
            if os.path.exists(c['dst']):
                backup_path = os.path.join(backup_dir, c['rel'])
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                shutil.copy2(c['dst'], backup_path)

        print(f"\n  备份已创建: {backup_dir}")
        print(f"  备份文件数: {len(modified_files)}")

    # 执行同步
    synced_count = 0
    for c in new_files + modified_files:
        os.makedirs(os.path.dirname(c['dst']), exist_ok=True)
        try:
            shutil.copy2(c['src'], c['dst'])
            print(f"  ✓ {c['rel']}")
            synced_count += 1
        except Exception as e:
            print(f"  ✗ {c['rel']}: {e}")

    print(f"\n  [COMPLETE] 同步了 {synced_count} 个文件")
    print(f"  请检查变更并提交:")
    print(f"    cd {SHOWCASE_DIR}")
    print(f"    git diff --stat")
    print(f"    git add packages/data-production-workflow/ && git commit")
    print(f"\n  [NEXT] 推荐后续直接在 packages/data-production-workflow/ 内开发。")
    print(f"  原目录 {DEV_DIR} 将逐步淘汰。")


def main():
    parser = argparse.ArgumentParser(
        description="过渡同步工具 — 从原开发目录同步改动到主仓库",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
推荐工作流:
  1. python tools/sync_from_dev.py --dry-run   # 预览变更
  2. python tools/sync_from_dev.py              # 执行同步
  3. git diff --stat                            # 检查变更
  4. git add packages/data-production-workflow/ && git commit

注意: 此工具是过渡方案。
推荐后续直接在 packages/data-production-workflow/ 内开发。
        """,
    )
    parser.add_argument('--dry-run', action='store_true',
                        help='预览模式：只显示变更，不执行操作')
    parser.add_argument('--no-backup', action='store_true',
                        help='同步前不备份（默认会备份被覆盖的文件）')

    args = parser.parse_args()
    sync(dry_run=args.dry_run, backup=not args.no_backup)


if __name__ == '__main__':
    main()
