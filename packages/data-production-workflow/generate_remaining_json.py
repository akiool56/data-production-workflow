#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate remaining JSON files to fill format gaps"""
import json, os, random

BASE_DIR = r"C:\Users\31085\Desktop\数据生产工作流"
POOL_DIR = os.path.join(BASE_DIR, "attachments_pool")

extra_json = {
    "01_互联网与平台业务": [
        {"name": "互联网产品数据", "keys": ["product_id","name","category","users","dau","mau","revenue_b","launch_date"], "rows": 40},
        {"name": "平台经济数据汇总", "keys": ["platform","type","gmv_b","users_m","take_rate","revenue_b","profit_b"], "rows": 30},
        {"name": "社交媒体指标数据", "keys": ["platform","month","dau_m","mau_m","avg_time_min","posts_billion","ads_revenue_b"], "rows": 36},
        {"name": "互联网行业季度报告", "keys": ["quarter","internet_users_m","mobile_pct","broadband_pct","avg_speed_mbps","data_usage_gb"], "rows": 16},
    ],
    "02_科技软件与AI工作流": [
        {"name": "AI模型评测数据", "keys": ["model_id","name","parameters_b","training_data_tokens","benchmark_score","inference_cost","release_date"], "rows": 30},
        {"name": "软件行业数据", "keys": ["company","product","category","revenue_b","users_m","growth_pct","market_share"], "rows": 30},
        {"name": "云计算服务指标", "keys": ["provider","service","month","revenue_b","users_m","uptime_pct","avg_cost"], "rows": 40},
        {"name": "开发者生态数据", "keys": ["platform","language","developers_m","repos_m","packages_m","contributors_m"], "rows": 20},
    ],
    "03_游戏与互动内容": [
        {"name": "游戏运营数据", "keys": ["game","platform","dau_k","mau_k","arpu","revenue_m","retention_d1","retention_d7"], "rows": 40},
        {"name": "电竞行业数据", "keys": ["event","game","prize_pool_m","viewers_m","teams","sponsors_m"], "rows": 25},
        {"name": "游戏发行数据", "keys": ["game","developer","publisher","genre","release_date","platforms","price","rating"], "rows": 40},
        {"name": "游戏玩家画像", "keys": ["segment","pct","avg_age","gender_ratio","avg_spend","preferred_genre","play_hours_weekly"], "rows": 15},
    ],
    "04_品牌市场与电商零售": [
        {"name": "品牌营销数据", "keys": ["brand","channel","spend_m","impressions_m","clicks_k","conversion_pct","roi"], "rows": 40},
        {"name": "电商平台运营数据", "keys": ["platform","month","gmv_b","orders_m","avg_order_value","active_sellers_k"], "rows": 30},
        {"name": "消费者调研数据", "keys": ["respondent","age_group","city_tier","income_level","brand_pref","channel_pref","monthly_spend"], "rows": 50},
        {"name": "零售品类数据", "keys": ["category","sales_b","growth_pct","online_pct","gross_margin","top_brand"], "rows": 25},
    ],
    "05_投资战略_专业服务与企业经营": [
        {"name": "私募股权投资数据", "keys": ["fund","sector","deal_size_m","valuation_b","revenue_m","investors","exit_strategy"], "rows": 30},
        {"name": "上市公司研究数据", "keys": ["ticker","company","sector","market_cap_b","pe_ratio","revenue_b","profit_b","debt_ratio"], "rows": 40},
        {"name": "管理咨询项目数据", "keys": ["project_id","client","industry","scope","duration_months","fee_m","outcome"], "rows": 25},
        {"name": "企业经营分析指标", "keys": ["company","quarter","revenue_m","cogs_m","opex_m","net_profit_m","cash_flow_m","headcount"], "rows": 30},
    ],
    "06_金融服务与财富投研": [
        {"name": "投资组合数据", "keys": ["portfolio_id","asset_class","allocation_pct","expected_return","risk_score","duration_years"], "rows": 30},
        {"name": "银行零售业务数据", "keys": ["product","customers_k","balance_b","yield_pct","cost_income_ratio","npl_pct"], "rows": 25},
        {"name": "基金业绩数据", "keys": ["fund_code","fund_name","type","nav","return_1y","return_3y","sharpe_ratio","max_drawdown"], "rows": 40},
        {"name": "宏观金融指标", "keys": ["month","m2_trillion","social_financing","loan_balance","deposit_rate","lpr_1y","lpr_5y"], "rows": 30},
    ],
    "07_教育科研与生命科学": [
        {"name": "科研项目数据", "keys": ["project_id","title","field","funding_k","duration_years","pi","institution","output"], "rows": 35},
        {"name": "临床试验数据", "keys": ["trial_id","phase","condition","enrollment","duration_months","success_rate","sponsor"], "rows": 25},
        {"name": "高校学科评估数据", "keys": ["university","subject","ranking","score","citations","faculty_count","budget_b"], "rows": 40},
        {"name": "医疗健康统计", "keys": ["year","hospitals","beds_k","doctors_k","nurses_k","patient_visits_m","avg_cost"], "rows": 12},
    ],
    "08_法律_政务与公共服务": [
        {"name": "政策法规数据", "keys": ["law_id","title","authority","category","year","status","effective_date"], "rows": 40},
        {"name": "政府公共服务数据", "keys": ["service","dept","annual_volume_k","online_pct","satisfaction","processing_days"], "rows": 30},
        {"name": "司法统计数据", "keys": ["year","civil_cases_k","criminal_cases_k","admin_cases_k","execution_cases_k","mediation_rate"], "rows": 12},
        {"name": "营商环境数据", "keys": ["indicator","score_2023","score_2024","rank","best_practice","gap"], "rows": 20},
    ],
}

count = 0
for cat_name, templates in extra_json.items():
    cat_path = os.path.join(POOL_DIR, cat_name)
    os.makedirs(cat_path, exist_ok=True)

    existing_json = len([f for f in os.listdir(cat_path) if f.endswith(".json") and os.path.isfile(os.path.join(cat_path, f))])
    needed = max(0, 12 - existing_json)

    for t in templates:
        if needed <= 0:
            break
        fname = t["name"] + ".json"
        fpath = os.path.join(cat_path, fname)
        if os.path.exists(fpath):
            continue

        keys = t["keys"]
        rows = t.get("rows", 30)
        random.seed(abs(hash(t["name"])) % 10000)

        data = []
        for ri in range(rows):
            item = {}
            for k in keys:
                kl = k.lower()
                if "id" in kl or "code" in kl:
                    item[k] = f"{cat_name[:2]}_{ri+1:04d}"
                elif "name" in kl or "title" in kl:
                    item[k] = f"Item_{ri+1}"
                elif any(x in kl for x in ["price","revenue","cost","gmv","sales","spend","income","fee","funding","budget","value","fine","premium","amount","capital","profit"]):
                    item[k] = round(random.uniform(0.1, 500), 2)
                elif any(x in kl for x in ["rate","pct","ratio","score","yield","margin","satisfaction","return"]):
                    item[k] = round(random.uniform(0, 100), 1)
                elif any(x in kl for x in ["count","number","users","employees","volume","quantity","k_","_k","_m"]):
                    item[k] = random.randint(10, 10000)
                elif any(x in kl for x in ["date","year","month"]):
                    item[k] = f"2024-{(ri%12)+1:02d}-{(ri%28)+1:02d}"
                elif any(x in kl for x in ["category","type","sector","industry","genre","class","channel"]):
                    item[k] = random.choice(["互联网","金融","科技","制造","医疗","教育","零售"])
                elif "status" in kl:
                    item[k] = random.choice(["active","pending","completed"])
                else:
                    item[k] = round(random.uniform(1, 1000), 2)
            data.append(item)

        output = random.choice([
            {"total": rows, "page": 1, "data": data},
            {"status": "ok", "count": rows, "results": data},
            data
        ])

        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        count += 1
        needed -= 1
        print(f"  [JSON] {cat_name[:6]}: {fname}")

print(f"\nDone: {count} new JSON files")
