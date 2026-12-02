# -*- coding: utf-8 -*-
"""
utils/exporter.py —— Excel 报表导出（openpyxl，中文不乱码）V1.5.0
------------------------------------------------------------------
报表：
  1) 学生多次考试汇总表（按考试日期横向对比，含所属年级）
  2) 某校/某年级/某考试的成绩明细表
  3) 各项目平均分统计表（含分学校对比）
  4) 异常数据表（导入报错，带"备注"说明原因）
  5) 缺考/免试/残疾名单表
  6) 日常参与情况考核成绩表
以及学生/体测/日常考核导入模板。
"""
import os

import config
import db
from utils import helpers

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_OK = True
except Exception:  # pragma: no cover
    OPENPYXL_OK = False


# ==================== 样式 ====================
HEADER_BG = "2C6BED"


def _require_openpyxl():
    if not OPENPYXL_OK:
        raise RuntimeError("缺少 openpyxl 库，无法导出 Excel。")


def _thin_border():
    side = Side(style="thin", color="C9D4E5")
    return Border(left=side, right=side, top=side, bottom=side)


def _write_title(ws, text, ncols, row=1):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(ncols, 1))
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(name=config.FONT_FAMILY, size=15, bold=True, color="1E293B")
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[row].height = 30


def _write_subtitle(ws, text, ncols, row=2):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(ncols, 1))
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(name=config.FONT_FAMILY, size=9, color="5A6B85")
    cell.alignment = Alignment(horizontal="center", vertical="center")


def _body_styles(ws):
    """
    预先做出 4 种正文单元格样式（居中/左对齐 × 普通/隔行底色），
    返回它们的 StyleArray。写数据时直接赋 cell._style，比逐格设 font/border 快 10 倍以上
    （openpyxl 每次设样式都要重新哈希样式对象，行数一多就很慢）。
    样式在临时工作表里生成，随后删除该表；样式本身留在工作簿的样式表里。
    """
    border = _thin_border()
    font = Font(name=config.FONT_FAMILY, size=10, color="1E293B")
    center = Alignment(horizontal="center", vertical="center")
    left = Alignment(horizontal="left", vertical="center")
    alt = PatternFill("solid", fgColor="F8FAFE")

    scratch = ws.parent.create_sheet("__style_probe__")
    styles = {}
    try:
        for key, align, use_fill in (("c0", center, False), ("c1", center, True),
                                     ("l0", left, False), ("l1", left, True)):
            cell = scratch.cell(row=1, column=len(styles) + 1)
            cell.font = font
            cell.border = border
            cell.alignment = align
            if use_fill:
                cell.fill = alt
            styles[key] = cell._style
    finally:
        try:
            ws.parent.remove(scratch)
        except Exception:
            pass
    return styles


def _write_table(ws, headers, rows, start_row, widths=None, center_cols=None,
                 progress_cb=None, progress_total=0, progress_text="正在写入数据…"):
    """写表格（表头 + 数据 + 列宽）。大数据量下走 StyleArray 快路径。"""
    border = _thin_border()
    head_font = Font(name=config.FONT_FAMILY, size=10, bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor=HEADER_BG)
    head_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=c, value=h)
        cell.font = head_font
        cell.fill = head_fill
        cell.alignment = head_align
        cell.border = border
    ws.row_dimensions[start_row].height = 24

    try:
        styles = _body_styles(ws)
    except Exception:
        styles = None

    total = len(rows)
    for idx, row in enumerate(rows):
        r = start_row + 1 + idx
        alt = 1 if idx % 2 else 0
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            if styles:
                key = ("c" if (center_cols is None or c in center_cols) else "l") + str(alt)
                cell._style = styles[key]
            else:
                cell.font = Font(name=config.FONT_FAMILY, size=10, color="1E293B")
                cell.border = border
                cell.alignment = Alignment(
                    horizontal="center" if (center_cols is None or c in center_cols)
                    else "left", vertical="center")
                if alt:
                    cell.fill = PatternFill("solid", fgColor="F8FAFE")
        if progress_cb and total and (idx % 200 == 0 or idx == total - 1):
            progress_cb(idx + 1, progress_total or total,
                        "%s %d/%d" % (progress_text, idx + 1, total))

    if widths:
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
    return start_row + 1 + total


def _num_or_text(value):
    text = helpers.clean_text(value)
    if text == "":
        return ""
    try:
        return float(text) if "." in text else int(text)
    except ValueError:
        return text


def _finalize(ws):
    ws.freeze_panes = "A4"
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def _save(wb, path):
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


# ==================== 1) 多次考试汇总 ====================
SUMMARY_ITEMS = [
    ("total_score", "总得分"),
    ("total_level", "总分评价"),
    ("bmi_score", "身高体重得分"),
    ("vital_capacity_score", "肺活量得分"),
    ("sit_reach_score", "坐位体前屈得分"),
    ("standing_jump_score", "立定跳远得分"),
    ("sit_up_score", "仰卧起坐得分"),
    ("pull_up_score", "引体向上得分"),
    ("run_50m_score", "50米跑得分"),
    ("run_800m_score", "800米跑得分"),
    ("run_1000m_score", "1000米跑得分"),
]


def export_student_summary(path, schools=None, keyword=""):
    """学生成绩汇总表：每次考试一列，横向对比。"""
    _require_openpyxl()
    rows = db.fetch_scores_joined(keyword=keyword)
    if schools:
        rows = [r for r in rows if (r["school"] or "") in schools]
    if not rows:
        raise ValueError("没有可导出的成绩数据。")
    dates = sorted({r["exam_date"] for r in rows if r["exam_date"]})
    stage_map = {}
    for r in rows:
        stage_map.setdefault(r["exam_date"], r.get("stage_period") or "")

    data = {}
    for r in rows:
        no = r["test_no"]
        data.setdefault(no, {"info": r, "dates": {}})
        data[no]["dates"][r["exam_date"]] = r

    date_heads = ["%s(%s)" % (helpers.format_exam_date(d), stage_map.get(d) or "—")
                  for d in dates]

    wb = Workbook()
    ws0 = wb.active
    ws0.title = "总览"
    head0 = ["测试号", "姓名", "年级", "班级", "学校"] + \
            [d + " 总得分" for d in date_heads] + ["趋势"]
    _write_title(ws0, "学生体测成绩汇总表（总览）", len(head0))
    _write_subtitle(ws0, "导出时间：%s    纳入考试：%s" %
                    (helpers.timestamp("%Y-%m-%d %H:%M"),
                     "、".join(helpers.format_exam_date(d) for d in dates)), len(head0))
    body0 = []
    for no, item in sorted(data.items(), key=lambda kv: (kv[1]["info"]["school"] or "",
                                                         kv[1]["info"]["test_no"] or "")):
        info = item["info"]
        line = [no, info["name"] or "", info.get("grade_display") or "—",
                info["class_name"] or "", info["school"] or ""]
        vals = []
        for d in dates:
            rec = item["dates"].get(d)
            line.append(_num_or_text(rec["total_score"] if rec else ""))
            v = helpers.safe_float(rec["total_score"] if rec else None)
            if v is not None:
                vals.append(v)
        if len(vals) >= 2:
            diff = vals[-1] - vals[0]
            line.append("↑ %.1f" % diff if diff > 0 else
                        ("↓ %.1f" % abs(diff) if diff < 0 else "持平"))
        else:
            line.append("—")
        body0.append(line)
    _write_table(ws0, head0, body0, 3,
                 widths=[13, 10, 9, 12, 16] + [15] * len(dates) + [10])
    _finalize(ws0)

    ws = wb.create_sheet("分项对比")
    head = ["测试号", "姓名", "班级", "学校", "项目"] + date_heads
    _write_title(ws, "学生成绩分项对比表", len(head))
    _write_subtitle(ws, "说明：同一学生的同一项目横向对比各次考试，空格表示该次考试无记录。",
                    len(head))
    body = []
    for no, item in sorted(data.items(), key=lambda kv: (kv[1]["info"]["school"] or "",
                                                         kv[1]["info"]["test_no"] or "")):
        info = item["info"]
        for col, label in SUMMARY_ITEMS:
            line = [no, info["name"] or "", info["class_name"] or "",
                    info["school"] or "", label]
            for d in dates:
                rec = item["dates"].get(d)
                line.append(_num_or_text(rec[col] if rec else ""))
            body.append(line)
    _write_table(ws, head, body, 3, widths=[13, 10, 12, 16, 16] + [15] * len(dates),
                 center_cols=set(range(1, 6 + len(dates))))
    _finalize(ws)
    return _save(wb, path)


# ==================== 2) 成绩明细 ====================
def export_detail(path, school="", grade="", exam_date="", stage=""):
    _require_openpyxl()
    rows = db.fetch_scores_joined(school=school, grade=grade, exam_date=exam_date,
                                  stage=stage)
    if not rows:
        raise ValueError("没有符合条件的成绩记录。")
    # 同一学生的记录排在一起：先按测试号，再按考试日期
    rows = sorted(rows, key=lambda r: ((r.get("test_no") or ""), (r.get("exam_date") or "")))
    head = ["序号", "测试号", "姓名", "身份证号", "性别", "年级", "时期", "班级", "学校",
            "考试日期", "学期"] + config.SCORE_HEADERS
    wb = Workbook()
    ws = wb.active
    ws.title = "成绩明细"
    _write_title(ws, "初中学生体测成绩明细表", len(head))
    _write_subtitle(ws, "学校：%s    年级：%s    考试：%s    导出时间：%s" %
                    (school or "全县/全部", grade or "全部",
                     helpers.format_exam_date(exam_date) if exam_date else "全部",
                     helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for i, r in enumerate(rows, start=1):
        line = [i, r["test_no"], r["name"] or "", r.get("id_card") or "",
                r["gender"] or "", r.get("grade_display") or "—",
                r.get("stage_period") or "—", r["class_name"] or "", r["school"] or "",
                helpers.record_label(r), r.get("semester") or ""]
        line += [_num_or_text(r[c]) for c in config.SCORE_COLUMNS]
        body.append(line)
    widths = [6, 13, 10, 22, 6, 9, 10, 12, 16, 12, 9] + [12] * len(config.SCORE_HEADERS)
    _write_table(ws, head, body, 3, widths=widths)
    _finalize(ws)
    return _save(wb, path)


# ==================== 3) 平均分统计 ====================
def compute_item_stats(rows):
    stats = []
    for col, label in config.STAT_ITEMS:
        values = []
        for r in rows:
            v = helpers.safe_float(r.get(col))
            if v is not None:
                values.append(v)
        if values:
            stats.append({"item": label, "avg": sum(values) / len(values),
                          "max": max(values), "min": min(values), "count": len(values)})
        else:
            stats.append({"item": label, "avg": None, "max": None, "min": None,
                          "count": 0})
    return stats


def export_avg_stats(path, school="", grade="", exam_date="", by_school=False):
    _require_openpyxl()
    rows = db.fetch_scores_joined(school=school, grade=grade, exam_date=exam_date)
    if not rows:
        raise ValueError("没有符合条件的成绩记录。")
    wb = Workbook()
    ws = wb.active
    ws.title = "项目平均分"
    head = ["项目", "有效人数", "平均分", "最高分", "最低分"]
    _write_title(ws, "各项目平均分统计表", len(head))
    _write_subtitle(ws, "范围：%s / %s / 考试 %s    导出时间：%s" %
                    (school or "全部学校", grade or "全部年级",
                     helpers.format_exam_date(exam_date) if exam_date else "全部考试",
                     helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for s in compute_item_stats(rows):
        body.append([s["item"], s["count"], helpers.fmt_avg(s["avg"]),
                     helpers.fmt_num(s["max"]) if s["max"] is not None else "",
                     helpers.fmt_num(s["min"]) if s["min"] is not None else ""])
    _write_table(ws, head, body, 3, widths=[16, 10, 12, 12, 12])
    _finalize(ws)

    # 等级率页
    totals = [helpers.safe_float(r.get("total_score")) for r in rows]
    totals = [v for v in totals if v is not None]
    rs = helpers.rate_stats(totals)
    ws_rate = wb.create_sheet("等级率")
    head2 = ["等级", "分数区间", "人数", "占比"]
    _write_title(ws_rate,
                 "总得分等级率统计（优秀≥90，良好80~89.9，及格60~79.9，不及格<60；"
                 "优良率=优秀率+良好率，合格率=100%-不及格率）", len(head2))
    _write_subtitle(ws_rate, "样本数：%d" % rs["total"], len(head2))
    ranges = {"优秀": "90 分及以上", "良好": "80 ~ 89.9 分",
              "及格": "60 ~ 79.9 分", "不及格": "59.9 分及以下"}
    body2 = [[k, ranges[k], rs["counts"][k], "%.2f%%" % rs["rates"][k]]
             for k in config.RATE_LEVELS]
    # 汇总率：优良率 = 优秀率 + 良好率；合格率 = 100% - 不及格率
    body2.append(["优良率", "优秀 + 良好", rs["extra_counts"]["优良"],
                  "%.2f%%" % rs["extra"]["优良率"]])
    body2.append(["合格率", "非不及格（60 分及以上）", rs["extra_counts"]["合格"],
                  "%.2f%%" % rs["extra"]["合格率"]])
    _write_table(ws_rate, head2, body2, 3, widths=[12, 24, 10, 12])
    _finalize(ws_rate)

    if by_school:
        schools = sorted({r["school"] for r in rows if r["school"]})
        ws2 = wb.create_sheet("分学校对比")
        head3 = ["项目"] + schools + ["全县平均"]
        _write_title(ws2, "各学校项目平均分对比", len(head3))
        _write_subtitle(ws2, "考试：%s" % (helpers.format_exam_date(exam_date)
                                          if exam_date else "全部考试"), len(head3))
        body3 = []
        for col, label in config.STAT_ITEMS:
            line = [label]
            school_avgs = []
            for sc in schools:
                sub = [r for r in rows if (r["school"] or "") == sc]
                vals = [helpers.safe_float(r.get(col)) for r in sub]
                vals = [v for v in vals if v is not None]
                avg = sum(vals) / len(vals) if vals else None
                if avg is not None:
                    school_avgs.append(avg)
                line.append(helpers.fmt_avg(avg) if avg is not None else "—")
            line.append(helpers.fmt_avg(sum(school_avgs) / len(school_avgs))
                        if school_avgs else "—")
            body3.append(line)
        _write_table(ws2, head3, body3, 3, widths=[16] + [14] * len(schools) + [12])
        _finalize(ws2)
    return _save(wb, path)


# ==================== 4) 异常数据表 ====================
def write_error_report(errors, path, title="导入异常数据表", extra_columns=None,
                       hint=""):
    """
    errors: [{'row','reason','remark','data'}]；备注列写明异常原因。
    extra_columns: 追加在最后的空白列（如 ['备注']），供用户填写后重新导入。
    hint: 副标题里的操作提示。
    """
    _require_openpyxl()
    if not errors:
        raise ValueError("没有任何异常数据。")
    keys = []
    for e in errors:
        for k in (e.get("data") or {}):
            if k and k not in keys:
                keys.append(k)
    extra_columns = [c for c in (extra_columns or []) if c not in keys]
    head = ["Excel行号", "异常原因（备注）"] + keys + extra_columns
    wb = Workbook()
    ws = wb.active
    ws.title = "异常数据"
    _write_title(ws, title, len(head))
    subtitle = "共 %d 条异常记录，请按“异常原因”修正后重新导入。" % len(errors)
    if extra_columns:
        subtitle += "身份证号校验不通过但确认注册的行，请在「%s」列填写：强行注册，再重新导入本表。" \
            % extra_columns[0]
    if hint:
        subtitle += hint
    _write_subtitle(ws, "%s导出时间：%s" %
                    (subtitle, helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for e in errors:
        data = e.get("data") or {}
        reason = e.get("reason") or e.get("remark") or ""
        body.append([e.get("row", ""), reason] + [data.get(k, "") for k in keys] +
                    [""] * len(extra_columns))
    _write_table(ws, head, body, 3, widths=[10, 52] + [14] * len(keys) +
                 [16] * len(extra_columns))
    for r in range(4, 4 + len(body)):
        ws.cell(row=r, column=2).alignment = Alignment(horizontal="left", vertical="center",
                                                       wrap_text=True)
        ws.cell(row=r, column=2).font = Font(name=config.FONT_FAMILY, size=10,
                                             color="C0262B")
    _finalize(ws)
    return _save(wb, path)


# ==================== 5) 缺考 / 免试 ====================
def export_missing_list(path, school="", grade="", exam_date=""):
    _require_openpyxl()
    rows = db.fetch_scores_joined(school=school, grade=grade, exam_date=exam_date)
    no_score = db.students_without_scores(school=school, grade=grade, exam_date=exam_date)

    wb = Workbook()
    ws = wb.active
    ws.title = "缺考免试名单"
    head = ["序号", "测试号", "姓名", "性别", "年级", "班级", "时期", "学校",
            "考试日期", "类型", "说明"]
    _write_title(ws, "缺考 / 免试 / 残疾 / 休学 / 转学 名单表", len(head))
    _write_subtitle(ws, "学校：%s    年级：%s    考试：%s%s    导出时间：%s" %
                    (school or "全部", grade or "全部",
                     helpers.format_exam_date(exam_date) if exam_date else "全部考试",
                     "" if exam_date else "（未选择考试，缺考部分不统计）",
                     helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    idx = 1
    for r in rows:
        exempt = helpers.clean_text(r.get("exempt"))
        if not exempt:
            continue
        kind = helpers.exempt_type(exempt) or "标记"
        if kind == "其他":
            kind = "标记"
        body.append([idx, r["test_no"], r["name"] or "", r["gender"] or "",
                     r.get("grade_display") or "—", r["class_name"] or "",
                     r.get("stage_period") or "—", r["school"] or "",
                     helpers.format_exam_date(r["exam_date"]), kind, exempt])
        idx += 1
    for s in no_score:
        body.append([idx, s["test_no"], s["name"] or "", s["gender"] or "",
                     helpers.grade_display(s["grade"]), s["class_name"] or "",
                     helpers.stage_of(s["grade"], exam_date) or "—",
                     s["school"] or "",
                     helpers.format_exam_date(exam_date) if exam_date else "—",
                     "缺考", "该次考试无成绩记录"])
        idx += 1
    if not body:
        body.append(["", "", "", "", "", "", "", "", "", "无", "该范围内没有缺考/免试学生"])
    _write_table(ws, head, body, 3, widths=[6, 13, 10, 6, 9, 12, 11, 16, 12, 12, 24])
    _finalize(ws)
    return _save(wb, path)


# ==================== 6) 日常参与情况考核 ====================
DAILY_TERMS = ["初一上学期", "初一下学期", "初二上学期", "初二下学期", "初三上学期"]
# 备注里用的短学期名：初一上学期 -> 初一上
TERM_SHORT = {t: t.replace("学期", "") for t in DAILY_TERMS}


def export_daily(path, school="", exam_date="", stage="", keyword="", grade=""):
    """
    日常考核导出（V4.0.3）：
      同一个学生只占一行，5 个学期的成绩横向铺开；
      同时带上测试号与身份证号，备注合并到最后一列。
    """
    _require_openpyxl()
    rows = db.fetch_daily(school=school, exam_date=exam_date, stage=stage,
                          keyword=keyword, grade=grade)
    if not rows:
        raise ValueError("没有符合条件的日常考核记录。")

    groups = {}
    for r in rows:
        key = (r.get("test_no") or r.get("id_card") or r.get("name") or "")
        g = groups.get(key)
        if g is None:
            g = {"test_no": r.get("test_no") or "", "name": r.get("name") or "",
                 "id_card": r.get("id_card") or "", "gender": r.get("gender") or "",
                 "grade": r.get("grade") or "", "class_name": r.get("class_name") or "",
                 "school": r.get("school") or "", "scores": {}, "remarks": []}
            groups[key] = g
        term = (r.get("stage") or "") + (r.get("semester") or "")
        if not term:
            term = r.get("stage_sem") or ""
        if term:
            g["scores"][term] = r.get("score") or ""
        if (r.get("remark") or "").strip():
            g["remarks"].append((term, r["remark"].strip()))

    # 学期列：标准 5 个 + 记录里出现的其它学期（避免丢数据）
    terms = list(DAILY_TERMS)
    for g in groups.values():
        for t in g["scores"]:
            if t and t not in terms:
                terms.append(t)

    ordered = sorted(groups.values(), key=lambda g: (g["grade"], g["school"],
                                                     g["class_name"], g["test_no"]))

    head = (["序号", "测试号", "姓名", "身份证号", "性别", "年级", "班级", "学校"] +
            terms + ["备注"])
    wb = Workbook()
    ws = wb.active
    ws.title = "日常考核成绩"
    _write_title(ws, "日常参与情况考核成绩表", len(head))
    _write_subtitle(ws, "范围：%s / 上传时间 %s / 年级 %s    共 %d 名学生    导出时间：%s" %
                    (school or "全部学校",
                     helpers.format_exam_date(exam_date) if exam_date else "全部时间",
                     stage or grade or "全部", len(ordered),
                     helpers.timestamp("%Y-%m-%d %H:%M")), len(head))

    body = []
    for i, g in enumerate(ordered, start=1):
        line = [i, g["test_no"], g["name"], g["id_card"], g["gender"],
                helpers.grade_display(g["grade"]), g["class_name"], g["school"]]
        line += [_num_or_text(g["scores"].get(t, "")) for t in terms]
        # 备注按学期顺序合并，带上学期前缀（同一句话出现在多个学期也不会被吞掉）
        notes = []
        for term, note in sorted(g["remarks"],
                                 key=lambda x: terms.index(x[0]) if x[0] in terms else 99):
            short = TERM_SHORT.get(term, term)
            notes.append("%s：%s" % (short, note) if short else note)
        line.append("；".join(notes))
        body.append(line)

    widths = [6, 14, 10, 22, 6, 9, 13, 16] + [13] * len(terms) + [26]
    _write_table(ws, head, body, 3, widths=widths)
    _finalize(ws)
    return _save(wb, path)


# ==================== 专项技能体测导出（V4.1.0） ====================
def export_skill(path, school="", grade="", exam_date=""):
    rows = db.fetch_skill(school=school, grade=grade, exam_date=exam_date)
    if not rows:
        raise ValueError("没有符合条件的专项技能体测记录。")
    head = ["序号", "测试号", "姓名", "身份证号", "性别", "年级", "班级", "学校",
            "考试时间", "专项技能体测得分", "免考"]
    wb = Workbook()
    ws = wb.active
    ws.title = "专项技能体测"
    _write_title(ws, "专项技能体测成绩表", len(head))
    _write_subtitle(ws, "范围：%s / 年级 %s / 考试时间 %s    共 %d 人    导出时间：%s" %
                    (school or "全部学校", grade or "全部",
                     helpers.format_exam_date(exam_date) if exam_date else "全部",
                     len(rows), helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for i, r in enumerate(rows, start=1):
        body.append([i, r.get("test_no") or "", r.get("name") or "",
                     r.get("id_card") or "", r.get("gender") or "",
                     r.get("grade_display") or "", r.get("class_name") or "",
                     r.get("school") or "", helpers.record_label(r),
                     _num_or_text(r.get("score")), r.get("exempt") or ""])
    _write_table(ws, head, body, 3,
                 widths=[6, 14, 10, 22, 6, 9, 13, 16, 13, 20, 12])
    _finalize(ws)
    return _save(wb, path)


# ==================== 中考成绩报表（V4.1.0） ====================
ZKH_PERIODS = ["初一", "初二", "初三"]
ZKH_DAILY_TERMS = ["初一上学期", "初一下学期", "初二上学期", "初二下学期", "初三上学期"]


def _zkh_remark(sport_ex, daily_sc, skill_ex):
    """备注：免考按类型合并。返回 '' 或 '初一、初二免试、初三缺考、专项技能免试'。"""
    groups = []          # [(类型, [时期...])]
    order = []

    def add(kind_text, label):
        if not kind_text:
            return
        for item in groups:
            if item[0] == kind_text:
                item[1].append(label)
                return
        groups.append((kind_text, [label]))
        order.append(kind_text)

    for stage in ZKH_PERIODS:
        info = sport_ex.get(stage) or {}
        add(helpers.clean_text(info.get("exempt")), stage)
    for term in ZKH_DAILY_TERMS:
        pass                      # 日常考核没有免考栏
    add(helpers.clean_text((skill_ex or {}).get("exempt")), "专项技能")

    parts = []
    for kind_text in order:
        labels = groups[order.index(kind_text)][1]
        parts.append("%s%s" % ("、".join(labels), kind_text))
    return "、".join(parts)


def export_zhongkao(path, school="", grade=""):
    """
    中考成绩报表：一个学生一行。
      合计得分 = 初一/初二/初三「总分评价」+ 专项技能得分 + 5 次日常考核
      任一项缺失 -> 合计留空；缺失项写在「缺失成绩待核对」，免考不重复写
    """
    students = [dict(r) for r in db.list_students(school=school, grade=grade,
                                                  limit=1000000)]
    if not students:
        raise ValueError("没有符合条件的学生。")
    students = sorted(students, key=lambda r: (r.get("school") or "",
                                               r.get("class_name") or "",
                                               r.get("test_no") or ""))
    score_rows = db.fetch_scores_joined(school=school, grade=grade)
    daily_rows = db.fetch_daily(school=school, grade=grade)
    skill_rows = db.fetch_skill(school=school, grade=grade)

    sport_by_no = {}
    for r in score_rows:
        stage = r.get("stage_period", "").replace("时期", "")
        if stage:
            sport_by_no.setdefault(r["test_no"], {})[stage] = r
    daily_by_stage = {}
    for r in daily_rows:
        daily_by_stage.setdefault((r.get("test_no") or ""), {})[
            r.get("stage_sem") or ""] = r
    skill_by_card = {r["id_card"]: r for r in skill_rows}

    head = ["序号", "学校", "班级", "身份证号", "姓名", "性别",
            "初一体测得分", "初一体测总分评价", "初二体测得分", "初二体测总分评价",
            "初三体测得分", "初三体测总分评价", "专项技能体测得分",
            "初一上学期日常考核", "初一下学期日常考核", "初二上学期日常考核",
            "初二下学期日常考核", "初三上学期日常考核",
            "日常考核合计得分", "所有成绩合计得分", "备注", "缺失成绩待核对"]
    wb = Workbook()
    ws = wb.active
    ws.title = "中考成绩"
    _write_title(ws, "初中学生中考体育成绩报表", len(head))
    _write_subtitle(ws, "范围：%s / 年级 %s    共 %d 人    导出时间：%s" %
                    (school or "全县/全部", grade or "全部", len(students),
                     helpers.timestamp("%Y-%m-%d %H:%M")), len(head))

    body, notes = [], []
    for i, stu in enumerate(students, start=1):
        no = stu["test_no"]
        card = helpers.normalize_id_card(stu.get("id_card") or "")
        sport = sport_by_no.get(no, {})
        daily = dict(daily_by_stage.get(no, {}))
        if not daily and card:
            # 日常考核按身份证号存，测试号缺失时用身份证兜底
            for r in daily_rows:
                if helpers.normalize_id_card(r.get("id_card") or "") == card:
                    daily[r.get("stage_sem") or ""] = r
        skill = skill_by_card.get(card) or {}

        line = [i, stu.get("school") or "", stu.get("class_name") or "",
                stu.get("id_card") or "", stu.get("name") or "",
                stu.get("gender") or ""]

        missing = []
        total_parts = []          # 合计用：总分评价 + 专项 + 日常
        complete = True

        for stage in ZKH_PERIODS:
            rec = sport.get(stage) or {}
            score = _num_or_text(rec.get("total_score"))
            level = _num_or_text(rec.get("total_level"))
            line += [score, level]
            if rec.get("total_level") in (None, ""):
                complete = False
                missing.append("%s体测系统不存在成绩" % stage)
            else:
                total_parts.append(helpers.safe_float(rec.get("total_level")))

        skill_score = _num_or_text(skill.get("score"))
        line.append(skill_score)
        if (skill.get("score") or "").strip() == "":
            complete = False
            missing.append("专项技能体测系统不存在成绩")
        else:
            total_parts.append(helpers.safe_float(skill.get("score")))

        daily_values = []
        daily_complete = True
        for term in ZKH_DAILY_TERMS:
            rec = daily.get(term) or {}
            val = _num_or_text(rec.get("score"))
            line.append(val)
            if (rec.get("score") or "").strip() == "":
                daily_complete = False
                daily_values.append(None)
                missing.append("%s日常考核系统不存在成绩" % term)
            else:
                daily_values.append(helpers.safe_float(rec.get("score")))

        # 日常考核合计：5 次齐全才相加
        line.append(sum(daily_values) if daily_complete and daily_values else "")
        # 所有成绩合计：三个总分评价 + 专项 + 5 次日常，任缺一项留空
        if daily_complete:
            total_parts.extend(daily_values)
        else:
            complete = False
        line.append(sum(total_parts) if complete
                    and all(v is not None for v in total_parts) else "")
        line.append(_zkh_remark(sport, daily, skill))
        line.append("；".join(missing))
        body.append(line)

    widths = [6, 16, 13, 22, 10, 6] + [12] * 6 + [16] + [15] * 5 + [14, 14, 30, 44]
    _write_table(ws, head, body, 3, widths=widths)
    _finalize(ws)
    return _save(wb, path)


# ==================== 缺失成绩名单（V2.1.2） ====================
def export_archive_gaps(path, gaps, stats=None, scope_text="", item_text="",
                        roster_errors=None):
    """
    导出“缺少某次考试/考核的学生名单”。
    gaps: db.find_archive_gaps() 的返回值
    工作表 1「缺失名单」：一人一行，列出缺失明细
    工作表 2「缺失明细」：一人一项一行，便于逐条补录
    """
    _require_openpyxl()
    stats = stats or {}
    wb = Workbook()

    # ---------- 表 1：缺失名单 ----------
    ws = wb.active
    ws.title = "缺失名单"
    head = ["序号", "测试号", "姓名", "年级", "班级", "学校", "身份证号",
            "缺失项数", "缺失明细"]
    _write_title(ws, "缺少成绩学生名单", len(head))
    _write_subtitle(
        ws, "范围：%s    检查项目：%s    共 %d 名学生，其中 %d 名存在缺失    导出时间：%s" %
        (scope_text or "全部学校 / 全部年级",
         item_text or "全部 %d 项" % (stats.get("checked") or 0),
         stats.get("students", 0), stats.get("missing_students", len(gaps)),
         helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for i, g in enumerate(gaps, start=1):
        body.append([i, g["test_no"], g["name"], g["grade_display"], g["class_name"],
                     g["school"], g["id_card"], g["missing_count"],
                     "、".join(g["missing_labels"])])
    if not body:
        body.append(["—", "—", "—", "—", "—", "—", "—", 0,
                     "所选范围内没有缺失，成绩档案完整"])
    _write_table(ws, head, body, 3,
                 widths=[6, 14, 11, 10, 14, 20, 22, 10, 46])
    _finalize(ws)

    # ---------- 表 2：缺失明细 ----------
    ws2 = wb.create_sheet("缺失明细")
    head2 = ["序号", "测试号", "姓名", "年级", "班级", "学校", "成绩类型", "缺少的成绩项"]
    _write_title(ws2, "缺失成绩明细（按学生逐项列出）", len(head2))
    _write_subtitle(ws2, "范围：%s    检查项目：%s" %
                    (scope_text or "全部学校 / 全部年级",
                     item_text or "全部 %d 项" % (stats.get("checked") or 0)), len(head2))
    body2 = []
    idx = 0
    for g in gaps:
        for key, label in zip(g["missing_keys"], g["missing_labels"]):
            idx += 1
            kind = "体测成绩" if key.startswith("sport:") else "日常考核成绩"
            body2.append([idx, g["test_no"], g["name"], g["grade_display"],
                          g["class_name"], g["school"], kind,
                          label.split(" ", 1)[-1]])
    if not body2:
        body2.append(["—", "—", "—", "—", "—", "—", "—", "无缺失"])
    _write_table(ws2, head2, body2, 3, widths=[6, 14, 11, 10, 14, 20, 14, 20])
    _finalize(ws2)

    # ---------- 表 3：名单异常（上传名单时才有） ----------
    if roster_errors:
        ws3 = wb.create_sheet("名单异常")
        head3 = ["Excel行号", "异常原因（备注）", "测试号", "姓名", "身份证号",
                 "性别", "班级", "年级", "学校"]
        _write_title(ws3, "上传名单中的异常数据（未参与缺失核查）", len(head3))
        _write_subtitle(ws3, "共 %d 条，请按“异常原因”核对后再上传。导出时间：%s" %
                        (len(roster_errors), helpers.timestamp("%Y-%m-%d %H:%M")),
                        len(head3))
        body3 = []
        for e in roster_errors:
            data = e.get("data") or {}
            body3.append([e.get("row", ""), e.get("reason", ""),
                          data.get("测试号", ""), data.get("姓名", ""),
                          data.get("身份证号", ""), data.get("性别", ""),
                          data.get("班级", ""), data.get("年级", ""),
                          data.get("学校", "")])
        _write_table(ws3, head3, body3, 3, widths=[10, 56, 14, 10, 22, 8, 14, 10, 18])
        _finalize(ws3)

    return _save(wb, path)


# ==================== 学生完整信息（V3.0.3） ====================
def export_students(path, school="", grade="", keyword=""):
    """导出系统内学生的完整信息（含强行注册标记与建档/更新时间）。"""
    _require_openpyxl()
    rows = db.list_students(keyword=keyword, school=school, grade=grade, limit=1000000)
    head = ["序号", "测试号", "姓名", "身份证号", "性别", "年级", "班级", "学校",
            "标记", "建档时间", "更新时间"]
    wb = Workbook()
    ws = wb.active
    ws.title = "学生信息"
    _write_title(ws, "学生完整信息表", len(head))
    _write_subtitle(ws, "范围：%s    共 %d 名学生    导出时间：%s" %
                    ("%s / %s" % (school or "全部学校", grade or "全部年级"), len(rows),
                     helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for i, r in enumerate(rows, start=1):
        d = dict(r)
        body.append([i, d.get("test_no", ""), d.get("name", ""), d.get("id_card", ""),
                     d.get("gender", ""), helpers.grade_display(d.get("grade")),
                     d.get("class_name", ""), d.get("school", ""),
                     "强行注册" if d.get("force_flag") else "",
                     (d.get("created_at") or "")[:19], (d.get("updated_at") or "")[:19]])
    if not body:
        body.append(["—"] * len(head))
        body[0][1] = "没有符合条件的学生"
    _write_table(ws, head, body, 3,
                 widths=[6, 14, 10, 22, 6, 10, 14, 18, 10, 19, 19])
    _finalize(ws)
    return _save(wb, path)


# ==================== 强行注册名单（V2.2.0） ====================
def export_forced_list(path, school=""):
    """身份证校验不通过但被强行注册的学生名单。"""
    _require_openpyxl()
    rows = db.list_forced_students(school=school)
    head = ["序号", "测试号", "姓名", "身份证号", "年级", "班级", "学校",
            "强行注册原因", "登记时间"]
    wb = Workbook()
    ws = wb.active
    ws.title = "强行注册名单"
    _write_title(ws, "强行注册学生名单", len(head))
    _write_subtitle(ws, "这些学生的身份证号未通过校验（格式/出生日期/校验码/性别不一致），"
                        "由操作人员确认后强行注册，请尽快核实并补正。范围：%s    导出时间：%s" %
                    (school or "全部学校", helpers.timestamp("%Y-%m-%d %H:%M")), len(head))
    body = []
    for i, r in enumerate(rows, start=1):
        body.append([i, r["test_no"], r["name"] or "", r["id_card"] or "",
                     r.get("grade_display") or "—", r["class_name"] or "",
                     r["school"] or "", r.get("force_reason") or "",
                     (r.get("created_at") or "")[:16]])
    if not body:
        body.append(["—", "—", "—", "—", "—", "—", "—", "没有强行注册的学生", "—"])
    _write_table(ws, head, body, 3, widths=[6, 14, 10, 22, 10, 14, 20, 40, 18])
    _finalize(ws)
    return _save(wb, path)


# ==================== 导入模板 ====================
def _sample_card(p17):
    """按 GB 11643 给示例身份证补校验位，模板里的示例本身要合法。"""
    total = sum(int(p17[i]) * helpers.ID_WEIGHTS[i] for i in range(17))
    return p17 + helpers.ID_CHECK_CODES[total % 11]


def write_import_template(kind, path):
    """kind = 'student' / 'score' / 'daily'"""
    _require_openpyxl()
    wb = Workbook()
    ws = wb.active
    if kind == "student":
        ws.title = "学生名单"
        head = [h for _, h in config.STUDENT_FIELDS]
        rows = [
            ["20260101", "张三", _sample_card("44030120090101123"), "男",
             "初一(1)班", "2026级", "示范中学"],
            ["20260102", "李四", _sample_card("44030120090202456"), "女",
             "初一(1)班", "2026级", "示范中学"],
        ]
        widths = [14, 10, 24, 8, 14, 10, 18]
        tips_head = "填写说明"
        tips = [
            "1. 第一行表头请勿修改，从第 2 行开始填数据。",
            "2. 测试号、姓名、身份证号、性别、班级、年级、学校 7 项全部必填，缺一项即列入异常。",
            "3. 年级填「2026级」这种写法（= 初一入学年份），成绩时期由它推算。",
            "4. 身份证号必须是 18 位且校验码正确、与性别一致；不通过可备注「强行注册」放行。",
            "5. 系统内身份证号唯一：一个身份证号只能对应一个测试号。",
            "6. 若系统中已有该生（测试号或身份证号相同）：7 项完全一致则跳过；"
            "有不一致会列出差异，可选择「以文件为准覆盖更新」。",
        ]
    elif kind == "skill":
        ws.title = "专项技能体测"
        head = [h for _, h in config.SKILL_FIELDS]
        rows = [["440301200901011235", "张三", "2023级", "95", ""]]
        widths = [24, 10, 10, 20, 12]
        tips_head = "填写说明"
        tips = [
            "1. 身份证号、姓名、年级、专项技能体测得分 必填；免考可选（免试 / 缺考 / 残疾）。",
            "2. 系统按身份证号匹配学生，并校验姓名、年级是否与系统一致。",
            "3. 每人只保留一条记录，重复导入会提示覆盖或跳过。",
            "4. 考试时间在导入时选择，必须是初三下学期（3~8 月），否则整行拦截。",
            "5. 免考学生也要在这里填一个固定分（按当地政策）。",
        ]
    elif kind == "daily":
        ws.title = "日常考核"
        head = [h for _, h in config.DAILY_FIELDS]
        rows = [["示范中学", "初一(1)班", _sample_card("44030120090101123"), "张三",
                 "男", "2026级", "95", "课堂表现优秀"]]
        widths = [18, 14, 24, 10, 8, 10, 24, 24]
        tips_head = "填写说明"
        tips = [
            "1. 学校、班级、身份证号、姓名、性别、年级、日常考核成绩 7 项全部必填；备注可选。",
            "2. 系统按身份证号匹配学生，并逐项校验 学校/班级/姓名/性别/年级 是否与系统一致，"
            "不一致会列入异常数据（可选择以文件为准更新学生信息）。",
            "3. 成绩上传时间在导入时选择（年月），系统按时间自动标注年级与学期。",
            "4. 学期规则：3~8 月为下学期，9~12 月及次年 1~2 月为上学期。",
            "5. 同一学生同一上传时间重复导入会提示覆盖或跳过。",
        ]
    else:
        ws.title = "成绩数据"
        head = ["测试号", "姓名"] + config.SCORE_HEADERS
        rows = [["20260101", "张三", "", "86.5", "良好", "168", "55", "19.5", "80",
                 "3200", "85", "12.5", "78", "195", "82", "45", "80", "", "", "7.8",
                 "85", "", "", "", "", "缓考后补测"]]
        widths = [14, 10] + [12] * len(config.SCORE_HEADERS)
        tips_head = "填写说明"
        tips = [
            "1. 测试号（或身份证号）为必需列，用于匹配学生；系统会校验姓名是否一致。",
            "2. 考试日期在导入时选择（年月），表中不需要填学年。",
            "3. 成绩列没有数据的留空即可，不要填“无”“/”等符号。",
            "4. 同一学生同一考试日期已有成绩时，会弹窗让你选择覆盖或跳过。",
            "5. 支持 .xlsx / .xlsm / .csv；.xls 请先另存为 .xlsx。",
            "6. 「备注」列可选，用于记录缓考、补测、器材故障等特殊情况，会随成绩一起保存并导出。",
        ]

    for r in [head] + rows:
        ws.append(r)
    border = _thin_border()
    for c, _ in enumerate(head, start=1):
        cell = ws.cell(row=1, column=c)
        cell.font = Font(name=config.FONT_FAMILY, size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=HEADER_BG)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

    ws2 = wb.create_sheet("填写说明")
    for i, t in enumerate([tips_head, ""] + tips, start=1):
        cell = ws2.cell(row=i, column=1, value=t)
        cell.font = Font(name=config.FONT_FAMILY, size=12 if i == 1 else 10,
                         bold=(i == 1), color="1E293B")
    ws2.column_dimensions["A"].width = 78
    return _save(wb, path)
