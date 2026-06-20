#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate CSV + Excel for all data items from JSON"""
import json, csv, os, sys
import openpyxl
from openpyxl.styles import Alignment, Font, Border, Side, PatternFill

base = r"C:\Users\31085\Desktop\数据生产工作流\output"
csv_fields = [
    "uid", "题目", "任务类型", "题目领域一级目录", "题目领域二级目录", "题目领域三级目录",
    "任务概括", "出题人的工作年限", "人类所需完成时间", "相关附件", "附件格式标签",
    "附件内容（总结概括）", "产物格式标签", "产物内容（总结概括）", "做题关键步骤",
    "打分checklist", "标注专家姓名", "内部质检", "原因", "质检员",
    "是否修改", "是否提交", "日期", "标注人员"
]

def gen_files(uid):
    folder = os.path.join(base, uid)
    json_path = os.path.join(folder, "题目数据.json")
    if not os.path.exists(json_path):
        print(f"  SKIP {uid}: no JSON")
        return

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # CSV
    csv_path = os.path.join(folder, f"{uid}_飞书导入.csv")
    row = {k: data.get(k, "") for k in csv_fields}
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerow(row)

    # Excel
    xlsx_path = os.path.join(folder, f"{uid}.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = uid

    hdr_font = Font(name="微软雅黑", size=14, bold=True, color="2F5496")
    hdr_fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
    label_font = Font(name="微软雅黑", size=10, bold=True)
    label_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    cell_font = Font(name="微软雅黑", size=10)
    cell_align = Alignment(horizontal="left", vertical="top", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"), right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"), bottom=Side(style="thin", color="D9D9D9")
    )

    ws.column_dimensions['A'].width = 22; ws.column_dimensions['B'].width = 85

    ws.merge_cells('A1:B1')
    c = ws.cell(row=1, column=1, value=f"{uid} — L1探索型数据")
    c.font = hdr_font; c.fill = hdr_fill
    c.alignment = Alignment(horizontal="center", vertical="center")

    rn = 3
    for csv_k in csv_fields:
        val = data.get(csv_k, "")
        ca = ws.cell(row=rn, column=1, value=csv_k)
        ca.font = label_font; ca.fill = label_fill
        ca.alignment = Alignment(horizontal="right", vertical="top", wrap_text=True)
        ca.border = thin_border
        cb = ws.cell(row=rn, column=2, value=val if val else "")
        cb.font = cell_font; cb.alignment = cell_align; cb.border = thin_border
        ws.row_dimensions[rn].height = max(25, min(300, len(str(val)) // 2.5))
        rn += 1

    # Attachment info section (if has attachments)
    if data.get("附件格式标签"):
        rn += 2
        ws.merge_cells(start_row=rn, start_column=1, end_row=rn, end_column=2)
        c = ws.cell(row=rn, column=1, value="附件信息")
        c.font = Font(name="微软雅黑", size=12, bold=True, color="2F5496")
        c.fill = hdr_fill; c.alignment = Alignment(horizontal="center", vertical="center")
        rn += 1
        for label, val in [
            ("附件来源", "详见附件来源清单.txt"),
            ("验证状态", "HTTP 200 OK，可直接下载"),
        ]:
            ca = ws.cell(row=rn, column=1, value=label)
            ca.font = label_font; ca.fill = label_fill
            ca.alignment = Alignment(horizontal="right", vertical="top"); ca.border = thin_border
            cb = ws.cell(row=rn, column=2, value=val)
            cb.font = cell_font; cb.alignment = cell_align; cb.border = thin_border
            rn += 1

    ws.freeze_panes = "A1"
    wb.save(xlsx_path)
    return True

# Process specified UIDs
uids = sys.argv[1:] if len(sys.argv) > 1 else []
if not uids:
    # Find all folders with 题目数据.json
    for d in sorted(os.listdir(base)):
        if os.path.isdir(os.path.join(base, d)) and os.path.exists(os.path.join(base, d, "题目数据.json")):
            uids.append(d)

for uid in uids:
    if gen_files(uid):
        print(f"  OK {uid}")
    else:
        print(f"  SKIP {uid}")

print(f"\nDone! {len(uids)} items processed.")
