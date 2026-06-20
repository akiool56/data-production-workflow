#!/usr/bin/env python3
"""
数据生产流水线 — 统一生产运行入口
====================================
从 services/pipeline_adapter 调用流水线能力，
支持 YAML 配置和 CLI 参数覆盖，自动生成 Production Run Report。

用法:
    python run_pipeline.py --config config/production_smoke_l1.yaml
    python run_pipeline.py --mode l1 --batch-size 3 --batch L1批次_0619 --seed 42

退出码:
    0 = 全部成功
    1 = 部分失败（有题目成功生成但存在失败）
    2 = 全部失败／配置错误
"""
import os
import sys
import argparse

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)


def main():
    parser = argparse.ArgumentParser(
        description="数据生产流水线 — 统一生产运行入口",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_pipeline.py --config config/production_smoke_l1.yaml
  python run_pipeline.py --mode l1 --batch-size 3 --batch L1批次_0619 --seed 42
  python run_pipeline.py --list-config
  python run_pipeline.py --version
        """,
    )
    parser.add_argument('--config', '-c', type=str, default='config/production_smoke_l1.yaml',
                        help='YAML配置文件路径 (默认: config/production_smoke_l1.yaml)')
    parser.add_argument('--mode', type=str, choices=['l1', 'l2'],
                        help='覆盖配置文件中的 mode (l1/l2)')
    parser.add_argument('--batch-size', type=int,
                        help='覆盖配置文件中的 batch_size')
    parser.add_argument('--batch', type=str,
                        help='覆盖配置文件中的 batch_name')
    parser.add_argument('--seed', type=int,
                        help='覆盖配置文件中的 seed')
    parser.add_argument('--list-config', action='store_true',
                        help='列出可用的配置文件')
    parser.add_argument('--version', action='store_true',
                        help='显示版本信息')

    args = parser.parse_args()

    if args.version:
        print("数据生产流水线 v3.3 — Iteration 14 (monorepo merge)")
        print(f"项目根: {PROJECT_ROOT}")
        print(f"流水线包: packages/data-production-workflow/")
        sys.exit(0)

    if args.list_config:
        config_dir = os.path.join(PROJECT_ROOT, 'config')
        if os.path.exists(config_dir):
            print("可用的配置文件:")
            for f in sorted(os.listdir(config_dir)):
                if f.endswith('.yaml') or f.endswith('.yml'):
                    fpath = os.path.join(config_dir, f)
                    size = os.path.getsize(fpath)
                    print(f"  {f} ({size} bytes)")
        else:
            print(f"[WARN] 配置文件目录不存在: {config_dir}")
            print("配置文件应位于 project-root/config/ 或 packages/data-production-workflow/config/")
        sys.exit(0)

    # 构建覆盖字典
    overrides = {}
    if args.mode:
        overrides['mode'] = args.mode
    if args.batch_size:
        overrides['batch_size'] = args.batch_size
    if args.batch:
        overrides['batch_name'] = args.batch
    if args.seed is not None:
        overrides['seed'] = args.seed

    # 加载并运行
    try:
        # 设置环境变量（production_runner 会读取）
        os.environ.setdefault("PROJECT_ROOT", PROJECT_ROOT)
        os.environ.setdefault("OUTPUT_ROOT", os.path.join(PROJECT_ROOT, "data"))

        from services.pipeline_adapter.production_runner import run_production_pipeline

        run_data = run_production_pipeline(
            config_path=args.config,
            overrides=overrides if overrides else None,
        )

        exit_code = run_data.get('exit_code', 2)
        sys.exit(exit_code)

    except ImportError as e:
        print(f"[ERROR] 导入失败: {e}")
        print("        pip install pyyaml  # 需要YAML支持")
        sys.exit(2)
    except FileNotFoundError as e:
        print(f"[ERROR] 文件未找到: {e}")
        print("        python run_pipeline.py --list-config")
        sys.exit(2)
    except Exception as e:
        print(f"[ERROR] 运行异常: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(2)


if __name__ == '__main__':
    main()
