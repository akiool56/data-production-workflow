"""
扫描所有历史产出目录，建立：
1. used_attachment_registry.json — 所有用过的附件URL和文件名
2. used_entities.json — 所有用过的企业名/产品名/场景关键词
3. question_history.jsonl — 补充所有历史题目
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm_client import DeepSeekClient

OUTPUT_DIR = "C:/Users/31085/Desktop/数据生产工作流/output"
REGISTRY_PATH = os.path.join(OUTPUT_DIR, "used_attachment_registry.json")
ENTITIES_PATH = os.path.join(OUTPUT_DIR, "used_entities.json")
HISTORY_PATH = os.path.join(OUTPUT_DIR, "question_history.jsonl")

# 已知的企业/平台名称字典
KNOWN_ENTITIES = [
    "阿里云", "腾讯云", "华为云", "百度云", "字节跳动", "抖音", "头条", "美团", "滴滴",
    "小红书", "应用宝", "拼多多", "京东", "淘宝", "天猫", "网易", "新浪", "搜狐",
    "比亚迪", "蔚来", "小鹏", "理想", "宁德时代",
    "红帽", "微派", "联合资信", "前海排排网",
    "微信", "支付宝", "QQ", "企业微信", "钉钉", "飞书",
    "米哈游", "莉莉丝", "鹰角", "腾讯游戏", "网易游戏",
    "中国移动", "中国联通", "中国电信",
    "华为", "小米", "OPPO", "vivo", "荣耀",
    "工商银行", "建设银行", "招商银行",
    "深交所", "上交所", "港交所",
]


def extract_entities(text: str) -> set:
    """从文本中提取已知企业名/产品名"""
    found = set()
    # 匹配已知实体
    for entity in KNOWN_ENTITIES:
        if entity in text:
            found.add(entity)
    # 匹配"某X公司" / "X公司" 模式
    for m in re.finditer(r'[（(]?([一-鿿]{2,10}(?:科技|技术|数据|咨询|医药|能源|金融|保险|证券|基金|资本|投资|集团|股份|有限|实业)有限公司?)[）)]?', text):
        found.add(m.group(1))
    # 匹配"某X" 模式的企业指代
    for m in re.finditer(r'某([一-鿿]{2,8}?(?:公司|企业|平台|品牌|银行|证券))', text):
        found.add(m.group(0))
    # 匹配引号中的产品/项目名（≥2字且不是纯通用词）
    common_words = {"背景", "数据", "报告", "分析", "总结", "问题", "方案", "研究", "调查", "信息", "情况", "结果", "附件", "附录"}
    for m in re.finditer(r'[「」""]([一-鿿\w]{2,20})[「」""]', text):
        name = m.group(1)
        if name not in common_words and not name.startswith("附件"):
            found.add(name)
    return found


def scan_output_directories():
    """扫描所有输出目录，收集附件使用历史和题目历史"""

    used_urls = set()
    used_fnames = set()
    used_entities = set()
    all_questions = []

    # 先加载已有的注册表
    if os.path.exists(REGISTRY_PATH):
        try:
            with open(REGISTRY_PATH, 'r', encoding='utf-8') as f:
                reg = json.load(f)
            used_urls.update(reg.get("urls", []))
            used_fnames.update(reg.get("fnames", []))
            used_entities.update(reg.get("entities", []))
            print(f"加载现有注册表: {len(used_urls)} URL, {len(used_fnames)} 文件名, {len(used_entities)} 实体")
        except Exception as e:
            print(f"加载注册表失败: {e}")

    # 加载已有历史
    if os.path.exists(HISTORY_PATH):
        try:
            with open(HISTORY_PATH, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            all_questions.append(json.loads(line))
                        except:
                            pass
            print(f"加载现有历史: {len(all_questions)} 条")
        except Exception as e:
            print(f"加载历史失败: {e}")

    # 扫描所有输出目录
    scanned_dirs = 0
    scanned_questions = 0

    for entry in os.listdir(OUTPUT_DIR):
        entry_path = os.path.join(OUTPUT_DIR, entry)
        if not os.path.isdir(entry_path):
            continue
        if entry.startswith('_'):
            continue

        # 查找目录中的完整数据JSON
        json_files = [f for f in os.listdir(entry_path) if f.endswith('_完整数据.json')]

        for jf in json_files:
            jf_path = os.path.join(entry_path, jf)
            try:
                with open(jf_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                questions = data if isinstance(data, list) else data.get("questions", [])

                for q in questions:
                    scanned_questions += 1
                    topic = q.get("题目", "")
                    uid = q.get("uid", "")

                    # 提取附件
                    for att in q.get("_附件详情", []):
                        url = att.get("来源URL", "")
                        fname = att.get("文件名", "")
                        if url:
                            used_urls.add(url)
                        if fname:
                            used_fnames.add(fname)

                    # 提取实体
                    entities = extract_entities(topic)
                    used_entities.update(entities)

                    # 添加到历史（如果还不存在）
                    exists = any(
                        old.get("uid") == uid or old.get("题目", "")[:50] == topic[:50]
                        for old in all_questions
                    )
                    if not exists and topic:
                        all_questions.append({
                            "uid": uid,
                            "题目": topic,
                            "任务概括": q.get("任务概括", ""),
                            "prod_desc": q.get("产物内容（总结概括）", ""),
                            "batch": entry,
                            "created_at": "",
                        })

                scanned_dirs += 1
                print(f"  [{entry}] {jf}: {len(questions)} 题")

            except Exception as e:
                print(f"  [{entry}] 读取失败: {e}")

        # 也扫描子目录中的题目文件夹
        for sub in os.listdir(entry_path):
            sub_path = os.path.join(entry_path, sub)
            if not os.path.isdir(sub_path):
                continue
            # 检查attachments目录
            att_dir = os.path.join(sub_path, "attachments")
            if os.path.isdir(att_dir):
                for att_file in os.listdir(att_dir):
                    used_fnames.add(att_file)

    print(f"\n扫描完成: {scanned_dirs} 个目录, {scanned_questions} 题")
    print(f"收集到: {len(used_urls)} 附件URL, {len(used_fnames)} 附件文件名, {len(used_entities)} 实体")

    # 保存注册表
    registry = {
        "urls": sorted(used_urls),
        "fnames": sorted(used_fnames),
        "entities": sorted(used_entities),
        "updated_at": "2026-06-17",
    }
    with open(REGISTRY_PATH, 'w', encoding='utf-8') as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)
    print(f"注册表已保存: {REGISTRY_PATH}")

    # 保存实体
    entities_data = {
        "entities": sorted(used_entities),
        "updated_at": "2026-06-17",
    }
    with open(ENTITIES_PATH, 'w', encoding='utf-8') as f:
        json.dump(entities_data, f, ensure_ascii=False, indent=2)
    print(f"实体表已保存: {ENTITIES_PATH}")

    # 补全历史（去重后写入）
    seen_uids = set()
    with open(HISTORY_PATH, 'w', encoding='utf-8') as f:
        for q in all_questions:
            uid = q.get("uid", "")
            if uid and uid not in seen_uids:
                seen_uids.add(uid)
                f.write(json.dumps(q, ensure_ascii=False) + "\n")
    print(f"历史已保存: {len(seen_uids)} 条 -> {HISTORY_PATH}")

    return registry, entities_data


if __name__ == "__main__":
    scan_output_directories()
