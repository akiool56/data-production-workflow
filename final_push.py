#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Final generation push to fill all remaining gaps"""
import os, csv, random
from openpyxl import Workbook

BASE = r"C:\Users\31085\Desktop\数据生产工作流\attachments_pool"

extra = {
    "01_互联网与平台业务": [
        ("xlsx", "中国互联网出海企业排名", ["排名","企业","出海产品","海外营收(亿)","主要市场","本地化团队"], 20),
        ("xlsx", "互联网行业融资数据", ["季度","融资总额(亿)","融资事件数","平均估值(亿)","最热赛道"], 16),
        ("xlsx", "中国在线音乐行业数据", ["年份","市场规模(亿)","用户数(亿)","付费率","版权支出"], 8),
        ("xlsx", "中国网络文学行业数据", ["年份","市场规模(亿)","作者数(万)","作品数(万)","读者数(亿)"], 8),
        ("csv", "APP用户留存数据", ["app","d0_users","d1_retention","d7_retention","d30_retention","dau","mau"], 50),
        ("csv", "互联网广告收入数据", ["company","quarter","ad_revenue","search_ad","display_ad","video_ad","social_ad"], 40),
    ],
    "02_科技软件与AI工作流": [
        ("xlsx", "中国智能硬件市场数据", ["年份","市场规模(亿)","智能穿戴","智能家居","智能安防","增速"], 8),
        ("xlsx", "中国开源社区数据", ["平台","开发者数(万)","项目数(万)","活跃度","中国占比"], 8),
        ("xlsx", "AI内容生成市场数据", ["应用","2023市场(亿)","2024市场(亿)","2025市场(亿)","增速"], 15),
        ("xlsx", "中国RPA市场数据", ["年份","规模(亿)","增速","金融业占比","制造业占比"], 8),
        ("csv", "软件版本发布数据", ["product","version","release_date","features","bugs_fixed","downloads"], 60),
        ("csv", "API调用统计数据", ["api_name","method","daily_calls","avg_latency","error_rate","users"], 50),
    ],
    "03_游戏与互动内容": [
        ("xlsx", "中国游戏出海收入Top30", ["排名","游戏","开发商","海外月流水","主要市场","上线时间"], 30),
        ("xlsx", "中国游戏直播行业数据", ["年份","市场规模(亿)","用户数(亿)","主播数(万)","平台营收"], 8),
        ("xlsx", "中国二次元用户数据", ["年份","用户数(亿)","核心用户(万)","年消费金额(亿)","偏好品类"], 8),
        ("xlsx", "中国云游戏市场数据", ["年份","市场规模(亿)","用户数(万)","付费率","平台数"], 8),
        ("csv", "游戏内虚拟道具数据", ["item_id","name","type","price","sales_volume","rarity","category"], 100),
        ("csv", "电竞选手数据", ["player","game","team","age","nationality","earnings","tournaments"], 80),
    ],
    "04_品牌市场与电商零售": [
        ("xlsx", "中国国潮品牌市场数据", ["年份","市场规模(亿)","增速","年轻群体占比","品类分布"], 8),
        ("xlsx", "中国社区团购数据", ["平台","2023GMV","2024GMV","覆盖城市","团长数","用户数"], 10),
        ("xlsx", "中国宠物经济数据", ["年份","市场规模(亿)","宠物食品","宠物医疗","宠物用品","增速"], 8),
        ("csv", "营销活动效果数据", ["campaign","channel","impressions","clicks","conversions","spend","revenue"], 80),
        ("csv", "电商评论数据", ["product_id","rating","review_length","helpful_votes","verified","date"], 200),
    ],
    "05_投资战略_专业服务与企业经营": [
        ("xlsx", "中国企业并购重组数据", ["年份","交易数","交易额(亿)","平均估值倍数","跨境占比","监管审核"], 12),
        ("xlsx", "中国家族办公室数据", ["年份","家办数量","管理规模(亿)","配置方向","单一家族占比"], 8),
        ("xlsx", "中国产业园发展数据", ["园区名称","面积(亩)","入驻企业数","年产值(亿)","税收(亿)","产业定位"], 30),
        ("csv", "企业经营风险数据", ["company","industry","debt_ratio","current_ratio","profit_margin","risk_score"], 100),
        ("csv", "投资项目池数据", ["project","sector","stage","amount_m","expected_irr","risk_level"], 100),
    ],
    "06_金融服务与财富投研": [
        ("xlsx", "中国ETF市场数据", ["年份","ETF数量","总规模(亿)","股票型","债券型","跨境ETF"], 10),
        ("xlsx", "中国信托行业数据", ["年份","管理规模(万亿)","单一信托","集合信托","财产权信托","报酬率"], 10),
        ("xlsx", "中国消费金融数据", ["年份","余额(万亿)","增速","不良率","持牌机构数","客单价"], 8),
        ("csv", "宏观经济时间序列", ["date","gdp_yoy","cpi","ppi","pmi","m2_yoy","loan_yoy","deposit_yoy"], 100),
        ("csv", "股票因子数据", ["code","date","pe","pb","market_cap","momentum_1m","volatility","turnover"], 200),
    ],
    "07_教育科研与生命科学": [
        ("xlsx", "中国研究生招生数据", ["年份","报名数(万)","录取数(万)","报录比","硕士","博士"], 12),
        ("xlsx", "中国职业教育数据", ["年份","市场规模(亿)","在线职教","职业培训","学历职教"], 8),
        ("xlsx", "中国生物医药投融资", ["年份","融资事件","总额(亿)","创新药占比","医疗器械占比"], 10),
        ("csv", "医学文献检索数据", ["pmid","title","authors","journal","year","doi","citations"], 200),
        ("csv", "高校招生数据", ["university","province","total_enrolled","science_eng","humanities","avg_score"], 150),
    ],
    "08_法律_政务与公共服务": [
        ("xlsx", "中国法治政府建设数据", ["年份","评估得分","政务公开","决策科学","执法规范","监督有力"], 8),
        ("xlsx", "中国检察工作数据", ["年份","批捕(万)","起诉(万)","公益诉讼","监督纠正"], 8),
        ("xlsx", "中国社区治理数据", ["年份","社区数(万)","社工数(万)","服务站","网格化管理"], 8),
        ("csv", "政策文件索引数据", ["doc_id","title","authority","year","category","keywords","effective"], 100),
        ("csv", "公共服务满意度数据", ["city","public_transport","healthcare","education","safety","environment","gov_service"], 100),
    ],
}

count = 0
for cat_name, templates in extra.items():
    cat_path = os.path.join(BASE, cat_name)
    for fmt, name, headers, rows in templates:
        fname = name + "." + fmt
        fpath = os.path.join(cat_path, fname)
        if os.path.exists(fpath):
            continue

        if fmt == "xlsx":
            wb = Workbook()
            ws = wb.active
            ws.title = name[:31]
            for ci, h in enumerate(headers, 1):
                ws.cell(row=1, column=ci, value=h)
            for ri in range(rows):
                for ci in range(1, len(headers) + 1):
                    ws.cell(row=ri + 2, column=ci, value=ri + 1)
            wb.save(fpath)
        elif fmt == "csv":
            with open(fpath, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(headers)
                for ri in range(rows):
                    row = []
                    for h in headers:
                        hl = h.lower()
                        if "id" in hl or "code" in hl:
                            row.append(f"ID_{ri+1:04d}")
                        elif "name" in hl:
                            row.append(f"Item_{ri+1}")
                        elif "date" in hl or "year" in hl:
                            row.append("2024")
                        else:
                            row.append(round(random.uniform(1, 10000), 2))
                    w.writerow(row)

        count += 1
        if count % 5 == 0 or count <= 3:
            print(f"  [{count}] {cat_name[:6]}: {name[:30]}")

print(f"\nTotal added: {count}")
