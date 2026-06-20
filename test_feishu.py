"""飞书API连接测试"""
import os
import sys
import tempfile

# 确保能导入同目录模块
sys.path.insert(0, r"C:\Users\31085\Desktop\数据生产工作流")
from feishu_api import create_feishu_client_from_config

# 1. 测试认证
print("=== 测试飞书连接 ===")
fc = create_feishu_client_from_config()
token = fc._get_token()
print(f"[OK] 认证成功，Token: {token[:20]}...")
print(f"   Base: {fc.base_token[:20]}... | Table: {fc.table_id}")

# 2. 测试获取表格字段
print("\n=== 获取表格字段 ===")
try:
    fields = fc.get_table_fields()
    for name, info in fields.items():
        ftype = info.get('type', '?')
        ftype_name = {1:"文本", 2:"数字", 3:"单选", 4:"多选", 5:"日期", 7:"勾选",
                      11:"人员", 15:"超链接", 17:"附件", 18:"单向关联", 20:"公式"}.get(ftype, f"未知({ftype})")
        print(f"  [LIST] {name} → {ftype_name}")
    print(f"  共 {len(fields)} 个字段")
except Exception as e:
    print(f"  [WARN] {e}")

# 3. 测试上传文件
print("\n=== 测试文件上传 ===")
tmp = os.path.join(tempfile.gettempdir(), "feishu_test.txt")
with open(tmp, 'w', encoding='utf-8') as f:
    f.write("飞书API测试文件内容 " * 10)
try:
    ft = fc.upload_file_to_bitable(tmp, "测试文件.txt")
    print(f"[OK] 上传成功! file_token: {ft}")

    # 4. 测试写入记录（含附件字段）
    print("\n=== 测试写入记录 ===")
    record_id = fc.create_record({
        "uid": "test_api_001",
        "题目": "这是一条API连通性测试题目（可删除）",
        "题目领域一级目录": "测试",
        "任务概括": "验证飞书API写入和附件上传功能",
        "相关附件": [{"file_token": ft}],
    })
    print(f"[OK] 记录创建成功! record_id: {record_id}")
    print(f"\n[LINK] 请打开飞书多维表格查看 test_api_001 这条记录，附件应可点击打开")

except Exception as e:
    print(f"[FAIL] 失败: {e}")

print("\n[DONE] 飞书API测试完成!")
