"""尝试从 wiki token 找到真实的 bitable base token"""
import sys
sys.path.insert(0, r"C:\Users\31085\Desktop\数据生产工作流")

import requests
from config import FEISHU_APP_ID, FEISHU_APP_SECRET

# 认证
r = requests.post(
    "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
    json={"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET},
    timeout=30
)
token = r.json()["tenant_access_token"]
headers = {"Authorization": f"Bearer {token}"}

wiki_token = "NXmSwad0liRilNkNRVLcigrdnWb"
table_id = "tbl3jLDCOg0YpVeW"

# 方法1：获取 wiki 节点信息
print("=== 方法1: wiki节点信息 ===")
r = requests.get(
    f"https://open.feishu.cn/open-apis/wiki/v2/spaces/get_node",
    params={"token": wiki_token},
    headers=headers, timeout=30
)
print(f"Status: {r.status_code}")
data = r.json()
if data.get("code") == 0:
    node = data["data"]["node"]
    print(f"节点类型: {node.get('obj_type')}")
    print(f"节点token: {node.get('obj_token')}")
    print(f"标题: {node.get('title')}")
    print(f"\n-> 真实 base token 可能是: {node.get('obj_token')}")
else:
    print(f"Error: {data.get('msg')}")

# 方法2：尝试通过 table 获取 app 信息
print("\n=== 方法2: 通过table查app ===")
r = requests.get(
    f"https://open.feishu.cn/open-apis/bitable/v1/apps/{wiki_token}",
    headers=headers, timeout=30
)
data = r.json()
print(f"Code: {data.get('code')} | Msg: {data.get('msg')}")
if data.get("code") == 0:
    print(f"App token: {data.get('data',{}).get('app',{}).get('app_token','?')}")
