#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Generic test-case review report generator.

Usage:
  python build_review_report.py --cases testcases.xlsx --review review-data.json \
      --outdir ./out --title "Beta版本测试用例评审报告" \
      --code-baseline "cddcp-org-service / cddcp-center-service"

The review JSON is described in references/review-data-schema.json. The script
does not evaluate code; it only turns a completed review matrix into a DOCX
report and an XLSX detail workbook.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter, OrderedDict
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

VERDICT_ORDER = ["一致", "部分一致", "不一致-用例问题", "不一致-代码问题", "无法判定", "设计缺陷", "需求冲突"]
VERDICT_COLOR = {
    "一致": "C6EFCE",
    "部分一致": "FFEB9C",
    "不一致-用例问题": "FFC7CE",
    "不一致-代码问题": "F8CBAD",
    "无法判定": "D9E1F2",
    "设计缺陷": "E4DFEC",
    "需求冲突": "FCE4D6",
}
ISSUE_ORDER = ["用例错误", "代码实现", "测试数据", "需求冲突", "前端不可验证", "环境依赖", "设计缺陷", "无"]
SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "—": 3}
BORDER = Border(left=Side(style="thin", color="BFBFBF"),
                right=Side(style="thin", color="BFBFBF"),
                top=Side(style="thin", color="BFBFBF"),
                bottom=Side(style="thin", color="BFBFBF"))


def find_header(ws):
    for row in range(1, min(ws.max_row, 20) + 1):
        vals = [str(ws.cell(row, c).value or "").strip() for c in range(1, min(ws.max_column, 20) + 1)]
        if "编号" in vals and "标题" in vals:
            return row, {v: i + 1 for i, v in enumerate(vals) if v}
    raise ValueError("未找到表头（需要同时包含“编号”和“标题”）")


def cell(ws, row, col):
    if not col:
        return ""
    value = ws.cell(row, col).value
    return "" if value is None else str(value)


def load_cases(path):
    wb = load_workbook(path, data_only=True)
    all_rows = []
    for ws in wb.worksheets:
        try:
            header_row, cols = find_header(ws)
        except ValueError:
            continue
        id_col = cols.get("编号")
        for r in range(header_row + 1, ws.max_row + 1):
            cid = cell(ws, r, id_col).strip()
            if not cid:
                continue
            all_rows.append({
                "id": cid,
                "title": cell(ws, r, cols.get("标题")),
                "steps": cell(ws, r, cols.get("步骤描述")),
                "expected": cell(ws, r, cols.get("预期结果")),
                "actual": cell(ws, r, cols.get("实际结果")),
                "step_result": cell(ws, r, cols.get("步骤结果")),
                "original_status": cell(ws, r, cols.get("执行结果")),
                "priority": cell(ws, r, cols.get("重要程度")),
                "type": cell(ws, r, cols.get("用例类型")),
                "version": cell(ws, r, cols.get("版本")),
                "owner": cell(ws, r, cols.get("维护人")),
                "module": "",
            })
        if all_rows:
            break
    if not all_rows:
        raise ValueError("工作簿中没有可用用例行")
    return all_rows


def load_review(path, source_cases):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    raw_cases = data.get("cases", {})
    if isinstance(raw_cases, list):
        case_map = {x.get("id"): x for x in raw_cases if x.get("id")}
    else:
        case_map = dict(raw_cases)
    rows = []
    for src in source_cases:
        rv = dict(case_map.get(src["id"], {}))
        module = rv.get("module") or src.get("module") or "未分组"
        rows.append({**src, **rv, "id": src["id"], "title": src.get("title") or src["title"],
                     "priority": src.get("priority") or src.get("priority"),
                     "type": src.get("type") or src.get("type"),
                     "original_status": rv.get("original_status") or src.get("original_status"),
                     "module": module,
                     "verdict": rv.get("verdict", "无法判定"),
                     "issue": rv.get("issue", "环境依赖"),
                     "severity": rv.get("severity", "—"),
                     "evidence": rv.get("evidence", "—"),
                     "note": rv.get("note", "未提供评审结论"),
                     "suggestion": rv.get("suggestion", "")})
    return data.get("meta", {}), data.get("module_notes", {}), data.get("issues", []), rows


def missing_ids(rows):
    groups = {}
    for r in rows:
        m = re.match(r"^(.*?)(\d+)$", r["id"])
        if m:
            groups.setdefault(m.group(1), []).append(int(m.group(2)))
    out = []
    for prefix, nums in groups.items():
        lo, hi = min(nums), max(nums)
        for n in range(lo, hi + 1):
            if n not in nums:
                out.append(f"{prefix}{n}")
    return out


def stats(rows):
    verdicts = Counter(r["verdict"] for r in rows)
    issues = Counter(r["issue"] for r in rows)
    return verdicts, issues


def style_header(ws, row=1):
    fill = PatternFill("solid", fgColor="1F4E78")
    font = Font(bold=True, color="FFFFFF", size=10)
    for c in ws[row]:
        c.fill = fill
        c.font = font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER


def width_table(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def build_xlsx(path, meta, issues, rows, outdir):
    wb = Workbook()
    verdicts, issue_counts = stats(rows)
    ws = wb.active
    ws.title = "评审总览"
    ws["A1"] = f"{meta.get('title', '测试用例评审报告')}总览"
    ws["A1"].font = Font(bold=True, size=16, color="1F4E78")
    ws.merge_cells("A1:C1")
    meta_rows = [
        ("评审对象", f"{meta.get('project', '')}（{len(rows)}条用例）"),
        ("代码基线", meta.get("code_baseline", "")),
        ("评审方式", meta.get("method", "静态代码走查 + 接口/数据库设计文档对照；未执行运行时用例")),
        ("评审日期", meta.get("review_date", datetime.now().strftime("%Y-%m-%d"))),
        ("原表执行状态", " / ".join(f"{k}{v}" for k, v in Counter(r.get("original_status") or "未标" for r in rows).items())),
        ("评审结论分布", "；".join(f"{k} {verdicts.get(k, 0)}" for k in VERDICT_ORDER)),
        ("问题归属分布", "；".join(f"{k} {issue_counts.get(k, 0)}" for k in ISSUE_ORDER)),
        ("核心结论", meta.get("summary", "用例存在较多与当前代码/文档不一致之处，详见关键问题与明细表。")),
    ]
    r = 3
    for label, value in meta_rows:
        ws.cell(r, 1, label).font = Font(bold=(label == "核心结论"))
        ws.cell(r, 2, value).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
        r += 1
    r += 1
    ws.cell(r, 1, "统计维度").font = Font(bold=True, color="FFFFFF")
    ws.cell(r, 2, "数量").font = Font(bold=True, color="FFFFFF")
    ws.cell(r, 3, "说明").font = Font(bold=True, color="FFFFFF")
    for c in range(1, 4):
        ws.cell(r, c).fill = PatternFill("solid", fgColor="1F4E78")
    # module table
    mod_order = []
    for x in rows:
        if x["module"] not in mod_order:
            mod_order.append(x["module"])
    r += 1
    for m in mod_order:
        sub = [x for x in rows if x["module"] == m]
        c = Counter(x["verdict"] for x in sub)
        ws.cell(r, 1, m)
        ws.cell(r, 2, len(sub))
        ws.cell(r, 3, "；".join(f"{k}{v}" for k, v in c.items()))
        r += 1
    width_table(ws, [24, 14, 100])
    style_header(ws, r - len(mod_order) - 1 if mod_order else r - 1)
    for row in ws.iter_rows(min_row=1, max_row=r - 1):
        for c in row:
            c.border = BORDER

    ws = wb.create_sheet("用例评审明细")
    headers = ["序号", "编号", "标题", "优先级", "类型", "原执行状态", "评审结论", "问题归属", "严重度", "代码/文档证据", "评审说明", "修改建议"]
    ws.append(headers)
    for i, x in enumerate(rows, 1):
        ws.append([i, x["id"], x["title"], x["priority"], x["type"], x["original_status"], x["verdict"], x["issue"], x["severity"], x["evidence"], x["note"], x["suggestion"]])
    width_table(ws, [6, 12, 34, 7, 10, 10, 14, 14, 7, 55, 65, 45])
    style_header(ws)
    for row in range(2, ws.max_row + 1):
        v = ws.cell(row, 7).value
        ws.cell(row, 7).fill = PatternFill("solid", fgColor=VERDICT_COLOR.get(v, "FFFFFF"))
        for c in ws[row]:
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")

    ws = wb.create_sheet("问题清单")
    headers = ["问题ID", "严重度", "问题类型", "关联用例", "问题描述", "代码/文档证据", "建议处理"]
    ws.append(headers)
    for it in issues:
        ws.append([it.get("id", ""), it.get("severity", ""), it.get("type", ""), it.get("cases", ""),
                   it.get("description", ""), it.get("evidence", ""), it.get("recommendation", "")])
    width_table(ws, [8, 7, 12, 30, 60, 55, 40])
    style_header(ws)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")

    ws = wb.create_sheet("编号缺口")
    ws.append(["缺失编号", "说明"])
    for m in missing_ids(rows):
        ws.append([m, "原Excel中无此用例；需确认是删除/遗漏/导出丢失"])
    width_table(ws, [16, 60])
    style_header(ws)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(path)


def set_cn_font(run):
    run.font.name = "微软雅黑"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    for r in p.runs:
        set_cn_font(r)
    return p


def add_para(doc, text, bold=False, size=10.5, color=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor(*color)
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph(text, style="List Bullet")
    return p


def add_table(doc, headers, rows, widths=None, font_size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    tblPr.append(tblPr.makeelement(qn("w:tblLayout"), {qn("w:type"): "fixed"}))
    for i, h in enumerate(headers):
        p = t.rows[0].cells[i].paragraphs[0]
        r = p.add_run(str(h))
        r.bold = True
        r.font.size = Pt(font_size)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        tcPr = t.rows[0].cells[i]._tc.get_or_add_tcPr()
        tcPr.append(tcPr.makeelement(qn("w:shd"), {qn("w:fill"): "D9E2F3"}))
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            p = cells[i].paragraphs[0]
            r = p.add_run("" if value is None else str(value))
            r.font.size = Pt(font_size)
    if widths:
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
            for row in t.rows:
                row.cells[i].width = Cm(w)
    return t


def build_docx(path, meta, module_notes, issues, rows, outdir):
    verdicts, issue_counts = stats(rows)
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "微软雅黑"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    for section in doc.sections:
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.0)

    # cover
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(120)
    r = p.add_run(meta.get("title", f"{meta.get('project', '')}测试用例评审报告"))
    r.bold = True
    r.font.size = Pt(28)
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x78)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(meta.get("project", ""))
    r.font.size = Pt(14)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(230)
    r = p.add_run("评审对象：{n}条测试用例\n代码基线：{code}\n评审日期：{date}\n评审方式：{method}".format(
        n=len(rows), code=meta.get("code_baseline", ""), date=meta.get("review_date", ""),
        method=meta.get("method", "静态代码走查 + 文档对照")))
    r.font.size = Pt(11)
    doc.add_page_break()

    # executive summary
    add_heading(doc, "一、执行摘要", 1)
    add_para(doc, f"本次评审以《{meta.get('project', '测试用例')}》{len(rows)}条用例为对象，逐条对照代码基线及相关接口/数据库设计文档，判断用例预期是否与当前实现一致。")
    add_para(doc, meta.get("summary", "总体结论：用例覆盖较完整，但部分用例存在预期过期、与代码实现冲突或无法判定等情况，不能直接作为验收基线。"), bold=True)
    orig = Counter(r.get("original_status") or "未标" for r in rows)
    add_para(doc, "原表执行状态：" + "；".join(f"{k} {v}" for k, v in orig.items()) + "。若实际结果列为空，原“通过”不能作为质量证据。")

    add_table(doc, ["评审结论", "数量", "占比", "说明"], [
        [k, verdicts.get(k, 0), f"{verdicts.get(k, 0) / len(rows) * 100:.1f}%" if rows else "0%", {
            "一致": "预期与当前后端实现/接口契约一致",
            "部分一致": "主路径一致，存在数据/文案/前端依赖",
            "不一致-用例问题": "用例预期本身错误或过期",
            "不一致-代码问题": "用例预期合理，但代码未实现（有效缺陷）",
            "无法判定": "依赖前端/job-service/TEE/环境",
            "设计缺陷": "观察型/条件型用例，无确定预期",
            "需求冲突": "用例与代码/单测相反，需产品裁决",
        }.get(k, "")] for k in VERDICT_ORDER
    ] + [["合计", len(rows), "100%", "—"]], widths=[3.5, 2.0, 2.0, 10.0], font_size=9)
    add_para(doc, "注：分类为“不一致-代码问题”的用例是有效测试用例，执行预期为失败；建议按缺陷单处理，而不是修改用例。", size=9)

    # scope / method
    add_heading(doc, "二、评审范围与方法", 1)
    add_para(doc, "2.1 代码与文档范围")
    add_para(doc, meta.get("scope", meta.get("code_baseline", "")))
    add_para(doc, "2.2 评审方法")
    for t in ["逐条阅读用例步骤与预期，提取可判定的业务规则。",
              "按 Controller → Service → Mapper → Entity/枚举/配置定位实现，记录文件与行号。",
              "对UI、外部job-service、TEE、邮件/短信、MinIO等无法从后端代码判断的部分标记“无法判定/环境依赖”。",
              "对代码与用例/文档矛盾项，不擅自选择一方，列为“需求冲突”。"]:
        add_bullet(doc, t)
    add_para(doc, "2.3 评审限制")
    add_para(doc, meta.get("limitations", "本次为静态评审，未部署环境、未运行接口、未执行前端用例；所有判断均为代码/文档级判断。"), size=9)

    # key issues
    add_heading(doc, "三、关键问题", 1)
    p0 = [x for x in issues if x.get("severity") == "P0"]
    p1 = [x for x in issues if x.get("severity") == "P1"]
    for title, items in [("3.1 P0级问题", p0), ("3.2 P1级问题", p1)]:
        add_para(doc, title, bold=True)
        if items:
            add_table(doc, ["问题ID", "问题", "关联用例", "证据摘要", "建议"],
                      [[x.get("id", ""), x.get("type", ""), x.get("cases", ""), x.get("evidence", ""), x.get("recommendation", "")] for x in items],
                      widths=[1.4, 2.6, 3.2, 6.4, 2.8], font_size=8)
        else:
            add_para(doc, "无。", size=9)

    # modules
    add_heading(doc, "四、分模块评审结论", 1)
    mod_order = []
    for x in rows:
        if x["module"] not in mod_order:
            mod_order.append(x["module"])
    for i, m in enumerate(mod_order, 1):
        add_heading(doc, f"4.{i} {m}", 2)
        add_para(doc, module_notes.get(m, "该模块未提供模块级说明，详见用例明细。"))
        sub = [x for x in rows if x["module"] == m]
        c = Counter(x["verdict"] for x in sub)
        add_para(doc, "结论分布：" + "；".join(f"{k} {v}" for k, v in c.items()), size=9)

    # quality
    add_heading(doc, "五、测试用例质量评估", 1)
    quality = meta.get("quality_notes") or [
        "现有执行记录不可审计：若实际结果、步骤结果为空，原“通过”缺少证据，不能作为验收依据。",
        "观察型/条件型用例过多：大量“记录实际行为”“若……则……”没有确定预期，应拆分为可判定用例。",
        "缺少故障注入与数据构造：失败路径、TEE、跨机构等场景没有可复现的构造步骤。",
        "固定数据不可复用：固定日期、固定条数、固定机构数应在用例前置条件中说明数据准备方式。",
        "前后端职责与验收边界不清：UI用例需前端工程和页面版本，后端接口用例需独立标注。",
    ]
    for i, t in enumerate(quality, 1):
        add_para(doc, f"5.{i} {t}")
    # original failed/skipped
    failed = [r for r in rows if r.get("original_status") in ("失败", "跳过")]
    add_heading(doc, "六、原表失败/跳过项复核", 1)
    if failed:
        add_para(doc, "下表给出原Excel中标记为失败/跳过的用例的代码级初步判断；执行失败不等于用例错误，需结合执行环境与前端版本复测。", size=9)
        add_table(doc, ["编号", "原状态", "静态复核", "主要说明"],
                  [[r["id"], r["original_status"], r["verdict"], r["note"]] for r in failed],
                  widths=[2.0, 1.6, 3.2, 9.8], font_size=8)
    else:
        add_para(doc, "原表没有失败/跳过记录。", size=9)

    # recommendations
    add_heading(doc, "七、修复与复测建议", 1)
    add_para(doc, "7.1 立即可修改的用例（不涉及代码）", bold=True)
    for t in ["统一修正与代码/接口文档冲突的预期结果；对固定日期、固定条数等数据改为可重复构造。",
              "将观察型/条件型用例拆成有确定预期的用例，或在需求澄清前单独管理。"]:
        add_bullet(doc, t)
    add_para(doc, "7.2 需要代码修复的项（按优先级）", bold=True)
    if issues:
        for it in p0 + p1:
            add_bullet(doc, f"{it.get('id', '')}（{it.get('severity', '')}）：{it.get('description', '')} —— {it.get('recommendation', '')}")
    else:
        add_bullet(doc, "无问题清单。")
    add_para(doc, "7.3 复测顺序", bold=True)
    for t in ["第一轮：关闭P0代码项，修正P0用例数据，优先执行未测P0用例。",
              "第二轮：关闭P1代码项，补齐前端工程后执行UI类用例。",
              "第三轮：端到端与安全专项（TEE、抓包、日志审计、跨部署隔离），输出证据包。"]:
        add_bullet(doc, t)
    add_para(doc, "7.4 准入建议：在P0项关闭前，不建议将该用例集直接作为Beta/验收基线；建议拆为“可执行用例集”与“需求澄清/差异跟踪清单”。")

    # appendix
    add_heading(doc, "八、附录：重点问题用例清单", 1)
    problem = [x for x in rows if x["verdict"] in ("不一致-用例问题", "不一致-代码问题", "需求冲突", "设计缺陷")]
    problem.sort(key=lambda x: (SEV_ORDER.get(x["severity"], 9), x["id"]))
    if problem:
        add_table(doc, ["编号", "标题", "优先级", "评审结论", "问题归属", "严重度", "说明摘要"],
                  [[x["id"], x["title"], x["priority"], x["verdict"], x["issue"], x["severity"], (x["note"][:80] + "…") if len(x["note"]) > 80 else x["note"]] for x in problem],
                  widths=[1.6, 4.0, 1.2, 2.2, 2.2, 1.2, 4.2], font_size=7.5)
    doc.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--review", required=True)
    ap.add_argument("--outdir", default="./test-case-review-output")
    ap.add_argument("--title", default="")
    ap.add_argument("--code-baseline", default="")
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    source = load_cases(args.cases)
    meta, module_notes, issues, rows = load_review(args.review, source)
    if args.title:
        meta["title"] = args.title
    if args.code_baseline:
        meta["code_baseline"] = args.code_baseline
    base = meta.get("title") or f"{meta.get('project', '测试用例')}评审报告"
    base = base.replace(".docx", "").replace(".xlsx", "")
    xlsx = os.path.join(args.outdir, base + "明细.xlsx")
    docx = os.path.join(args.outdir, base + ".docx")
    build_xlsx(xlsx, meta, issues, rows, args.outdir)
    build_docx(docx, meta, module_notes, issues, rows, args.outdir)
    verdicts, issue_counts = stats(rows)
    print("cases:", len(rows))
    print("verdicts:", dict(verdicts))
    print("issues:", dict(issue_counts))
    print("xlsx:", xlsx)
    print("docx:", docx)


if __name__ == "__main__":
    main()
