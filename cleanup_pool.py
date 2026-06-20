"""
附件池整理脚本 - 重命名文件 + 修正索引元数据
"""
import os
import json
import shutil

POOL_DIR = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"
INDEX_PATH = os.path.join(POOL_DIR, "附件池索引.json")

# 文件重命名映射: {old_filename: (new_filename, source_url, domains, description)}
RENAME_MAP = {
    # 人民日报/CNNIC 互联网报告
    "paper.people.com.cn_rmrb_pc_attachement_202507_22_fbb7fc79-8.pdf": (
        "CNNIC_中国互联网发展统计报告_2025.pdf",
        "https://paper.people.com.cn/rmrb/pc/attachement/202507/22/fbb7fc79-8553-487d-8c98-63d27b3e804d.pdf",
        ["互联网与平台业务"],
        "CNNIC第56次中国互联网络发展状况统计报告2025"
    ),
    # 商务部电子商务
    "PDF 直播电商规范发展探索final.pdf": (
        "商务部_中国电子商务报告_2025.pdf",
        "https://ciecc.ec.com.cn/upload/article/20250508/20250508102036216.pdf",
        ["互联网与平台业务", "品牌市场与电商零售"],
        "商务部中国电子商务发展报告2025"
    ),
    # USCC AI报告 (英文，但内容相关)
    "[PDF] How China's Open AI Strategy Reinforces Its Industrial.pdf": (
        "USCC_China_Open_AI_Strategy_2025.pdf",
        "https://www.uscc.gov/sites/default/files/2026-03/Two_Loops--How_Chinas_Open_AI_Strategy_Reinforces_Its_Industrial_Dominance.pdf",
        ["科技软件与AI工作流"],
        "USCC报告：中国开源AI战略与产业主导地位2025"
    ),
    # USCC 年度报告
    "[PDF] 2025 Annual Report to Congress.pdf": (
        "USCC_2025_Annual_Report_to_Congress.pdf",
        "https://www.uscc.gov/sites/default/files/2025-11/2025_Annual_Report_to_Congress.pdf",
        ["法律、政务与公共服务", "投资战略、专业服务与企业经营"],
        "美中经济与安全审查委员会2025年度国会报告"
    ),
    # 中国电竞报告
    "中国电竞产业现状调查与研究发展前景预测报告 （2025-2032年） 中国产业研究报告 www.chinabaoga.pdf": (
        "中国电竞产业研究发展前景预测_2025-2032.pdf",
        "https://www.chinabaogao.com/pdf/23/24/762324.pdf",
        ["游戏与互动内容"],
        "中国电竞产业现状调查与发展前景预测报告2025-2032"
    ),
    # 直播电商
    "直播电商研究报告.pdf": (
        "直播电商行业研究报告_2025.pdf",
        "https://26202256.s21i.faiusr.com/61/ABUIABA9GAAg2_KqnQYo0LycIQ.pdf",
        ["品牌市场与电商零售", "互联网与平台业务"],
        "直播电商行业市场研究报告2025"
    ),
    # SGX公司年报 (可用作企业分析附件)
    "[PDF] FLOURISHING TODAY BLOOMING TOMORROW - Singapore Exchan.pdf": (
        "SGX_上市公司年度报告_2025.pdf",
        "https://links.sgx.com/1.0.0/corporate-announcements/ZTOYCNW9T5OKM7KP/881428_CAO_Annual_Report_2025.pdf",
        ["金融服务与财富投研", "投资战略、专业服务与企业经营"],
        "新加坡交易所上市公司2025年度报告(中通云仓)"
    ),
    # Sands China 年报
    "[PDF] (Incorporated in the Cayman Islands with limited liabi.pdf": (
        "SandsChina_2025_Annual_Report.pdf",
        "https://investor.sandschina.com/system/files-encrypted/nasdaq_kms/assets/2025/03/26/20-30-05/6_NotificationLetter_RH_ENG.pdf",
        ["金融服务与财富投研", "投资战略、专业服务与企业经营"],
        "金沙中国2025年度报告"
    ),
    # MERICS 平台经济
    "[PDF] CHINA'S DIGITAL PLATFORM ECONOMY.pdf": (
        "MERICS_China_Digital_Platform_Economy_2020.pdf",
        "https://merics.org/sites/default/files/2020-06/MERICSReportDigitalPlatformEconomyEN02.pdf",
        ["互联网与平台业务", "投资战略、专业服务与企业经营"],
        "MERICS报告：中国的数字平台经济"
    ),
    # Futu 年度业绩
    "[PDF] 2025 ANNUAL RESULTS ANNOUNCEMENT.pdf": (
        "富途控股_2025年度业绩公告.pdf",
        "https://newsfile.futunn.com/public/NN-PersistNoticeAttachment/7781/20260327/12075229-0.PDF",
        ["金融服务与财富投研"],
        "富途控股2025年度业绩公告"
    ),
    # 高等教育质量报告
    "中国高等教育质量监测统计指标体系 （2025 年版） 教育发展规划司 2025 年2 月.pdf": (
        "教育部_中国高等教育质量监测统计指标体系_2025.pdf",
        "https://zpb.slu.edu.cn/_upload/article/files/0a/7c/b69716df4a52a2fe4553666aedf2/7ac328df-ad66-4108-96bd-2e9d72af0b42.pdf",
        ["教育科研与生命科学"],
        "教育部：中国高等教育质量监测统计指标体系2025年版"
    ),
    # 法治建设
    "sinoss.net_uploadfile_2018_0607_20180607111013204.pdf": (
        "中国法治建设年度报告_部分章节.pdf",
        "https://www.sinoss.net/uploadfile/2018/0607/20180607111013204.pdf",
        ["法律、政务与公共服务"],
        "中国法治建设年度报告(中国法学会)"
    ),
    # 人民日报营商环境
    "paper.people.com.cn_rmrb_pc_attachement_202511_27_d7382a55-a.pdf": (
        "人民日报_中国营商环境报告_2025.pdf",
        "https://paper.people.com.cn/rmrb/pc/attachement/202511/27/d7382a55-aeae-444c-8090-cb39ec3b355c.pdf",
        ["法律、政务与公共服务", "投资战略、专业服务与企业经营"],
        "人民日报：中国营商环境优化报告2025"
    ),
}

def main():
    print("附件池整理 - 重命名 + 修正索引")

    index = {}
    if os.path.exists(INDEX_PATH):
        with open(INDEX_PATH, 'r', encoding='utf-8') as f:
            index = json.load(f)

    renamed = 0
    for old_name, (new_name, url, domains, desc) in RENAME_MAP.items():
        old_path = os.path.join(POOL_DIR, old_name)
        new_path = os.path.join(POOL_DIR, new_name)

        if os.path.exists(old_path):
            if os.path.exists(new_path):
                print(f"[SKIP] 目标已存在: {new_name}")
                os.remove(old_path)
            else:
                os.rename(old_path, new_path)
                print(f"[RENAME] {old_name[:50]}... -> {new_name}")
                renamed += 1

            # 更新索引
            index[new_name] = {
                "来源URL": url,
                "领域": domains,
                "描述": desc,
            }
            # 删除旧索引
            if old_name in index:
                del index[old_name]
        elif os.path.exists(new_path):
            # 文件已改名，只需更新索引
            if new_name not in index:
                index[new_name] = {
                    "来源URL": url,
                    "领域": domains,
                    "描述": desc,
                }
            print(f"[INDEX] 更新索引: {new_name}")
        else:
            print(f"[MISS] 文件不存在: {old_name}")

    # 保存索引
    with open(INDEX_PATH, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"\n整理完成: {renamed}个重命名, 索引共{len(index)}个文件")

    # 按领域统计
    from collections import Counter
    domain_count = Counter()
    for info in index.values():
        for d in info.get('领域', []):
            domain_count[d] += 1

    print("\n领域覆盖:")
    for domain, count in domain_count.most_common():
        print(f"  {domain}: {count}个文件")

if __name__ == "__main__":
    main()
