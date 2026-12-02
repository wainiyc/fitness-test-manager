# -*- coding: utf-8 -*-
"""
utils/importer.py —— Excel 导入（先完整校验，再入库）V1.5.0
------------------------------------------------------------------
三类导入：
  1) 学生名单：测试号 + 姓名必填，年级写成「2023级」（= 初一入学年份）
  2) 体测成绩：按考试日期（年月）导入，测试号/身份证号匹配 + 姓名一致性校验
  3) 日常参与情况考核：按身份证号匹配 + 姓名一致性校验，自动标注年级与学期

所有校验不通过的行都会带着"异常原因"返回，由界面导出异常数据表。
支持 .xlsx / .xlsm / .csv
"""
import csv
import os
import sqlite3

import config
import db
from utils import helpers


class ImportError_(Exception):
    """导入过程中的致命错误（文件格式不对等）。"""


# ==================== 读表 ====================
def read_table(path, progress_cb=None):
    """读取表格，返回 (表头list, 数据行list, 表头所在Excel行号)。"""
    if not os.path.exists(path):
        raise ImportError_("文件不存在：%s" % path)
    ext = os.path.splitext(path)[1].lower()
    raw_rows = []
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        except Exception as exc:
            raise ImportError_("无法读取该 Excel：%s\n（若是 .xls 老格式，请先另存为 .xlsx）" % exc)
        try:
            ws = wb[wb.sheetnames[0]]
            for row in ws.iter_rows(values_only=True):
                raw_rows.append(list(row))
        finally:
            wb.close()
    elif ext in (".csv", ".txt"):
        content = None
        for enc in ("utf-8-sig", "gbk", "utf-8"):
            try:
                with open(path, "r", encoding=enc, newline="") as fh:
                    content = list(csv.reader(fh))
                break
            except UnicodeDecodeError:
                continue
        if content is None:
            raise ImportError_("CSV 编码无法识别，请另存为 UTF-8 或使用 xlsx。")
        raw_rows = content
    else:
        raise ImportError_("仅支持 .xlsx / .xlsm / .csv 文件，请另存为 xlsx 后重试。")

    if not raw_rows:
        raise ImportError_("文件是空的，没有任何内容。")

    header_idx = 0
    for i, row in enumerate(raw_rows[:20]):
        if sum(1 for c in row if helpers.clean_text(c)) >= 2:
            header_idx = i
            break
    headers = [helpers.clean_text(c) for c in raw_rows[header_idx]]
    rows = []
    for row in raw_rows[header_idx + 1:]:
        if not any(helpers.clean_text(c) for c in row):
            continue
        rows.append(list(row) + [""] * (len(headers) - len(row)))
        if progress_cb and len(rows) % 100 == 0:
            progress_cb(0, 0, "已读取 %d 行…" % len(rows))
    if not rows:
        raise ImportError_("表头下面没有数据行，请检查表格内容。")
    return headers, rows, header_idx + 1


def _resolve_headers(headers, aliases, strict_required=(), required_names=None):
    norm = [helpers.normalize_header(h) for h in headers]
    mapping = {}
    for field, alias_list in aliases.items():
        for alias in alias_list:
            target = helpers.normalize_header(alias)
            if target in norm:
                mapping[field] = norm.index(target)
                break
    for req in strict_required:
        if req not in mapping:
            cn = (required_names or {}).get(req, req)
            raise ImportError_("缺少必需列：%s\n请使用系统提供的导入模板。" % cn)
    return mapping


def _error_item(excel_row, reason, headers, row):
    data = {}
    for i, h in enumerate(headers):
        if h:
            data[h] = helpers.clean_text(row[i] if i < len(row) else "")
    return {"row": excel_row, "reason": reason, "remark": reason, "data": data}


def _names_equal(a, b) -> bool:
    """姓名比较：忽略空格差异。"""
    return helpers.clean_text(a).replace(" ", "") == helpers.clean_text(b).replace(" ", "")


# ==================== 学生导入 ====================
# 学生名单 7 项全部必填（V3.0.0）
REQUIRED_STUDENT_FIELDS = tuple(config.STUDENT_COMPARE_FIELDS)


def validate_students(path, progress_cb=None):
    """
    学生名单校验（V3.0.0）：
      * 测试号、姓名、身份证号、性别、班级、年级、学校 7 项**全部必填**
      * 系统内已有（测试号或身份证号任一相同）且 7 项完全一致 -> 计入 same（跳过）
      * 已有但有不一致 -> 计入 differ（并进异常表，写明哪项不同），可由用户选择覆盖更新
      * 系统内没有 -> 计入 valid（新增）
    返回 {valid, same, differ, errors, total}
    """
    headers, rows, first_row = read_table(path, progress_cb)
    mapping = _resolve_headers(headers, config.STUDENT_HEADER_ALIASES,
                               strict_required=REQUIRED_STUDENT_FIELDS,
                               required_names=config.STUDENT_COMPARE_LABELS)
    by_no = db.student_index_by_no()
    by_card = db.student_index_by_card()
    valid, same, differ, errors = [], [], [], []
    total = len(rows)
    seen_no, seen_card = {}, {}

    for i, row in enumerate(rows):
        excel_row = first_row + 1 + i
        if progress_cb:
            progress_cb(i + 1, total, "正在校验第 %d/%d 行…" % (i + 1, total))

        def cell(field):
            idx = mapping.get(field)
            return row[idx] if idx is not None and idx < len(row) else ""

        raw = {f: cell(f) for f in config.STUDENT_COMPARE_FIELDS}
        if not any(helpers.clean_text(v) for v in raw.values()):
            continue                                  # 整行空白

        # ---- 7 项必填 ----
        blanks = [config.STUDENT_COMPARE_LABELS[f] for f in config.STUDENT_COMPARE_FIELDS
                  if not helpers.clean_text(raw[f])]
        if blanks:
            errors.append(_error_item(
                excel_row, "缺少信息：%s（7 项必填）" % "、".join(blanks), headers, row))
            continue

        test_no = helpers.clean_text(raw["test_no"])
        name = helpers.clean_text(raw["name"])
        id_card = helpers.normalize_id_card(raw["id_card"])
        gender = helpers.normalize_gender(raw["gender"])
        raw_grade = helpers.clean_text(raw["grade"])
        grade = helpers.normalize_grade(raw_grade)
        if not grade:
            errors.append(_error_item(
                excel_row, "年级「%s」写法不对，请填「2023级」这种写法（= 初一入学年份）"
                % raw_grade, headers, row))
            continue

        # ---- 身份证严格校验（备注写「强行注册」可放行）----
        force_note = cell("force_note")
        forced = False
        force_reason = ""
        card_err = helpers.check_id_card(id_card, gender)
        if card_err:
            if helpers.is_force_note(force_note):
                forced = True
                force_reason = card_err
            else:
                errors.append(_error_item(
                    excel_row,
                    "%s。如确认要注册，请在异常表「备注」列填「强行注册」后重新导入该表"
                    % card_err, headers, row))
                continue

        data = {"test_no": test_no, "name": name, "id_card": id_card, "gender": gender,
                "class_name": helpers.clean_text(raw["class_name"]), "grade": grade,
                "school": helpers.clean_text(raw["school"]),
                "force_flag": 1 if forced else 0, "force_reason": force_reason,
                "_row": excel_row}

        # ---- 文件内重复 ----
        if test_no in seen_no:
            errors.append(_error_item(
                excel_row, "文件内测试号重复（首次出现在第 %d 行）" % seen_no[test_no],
                headers, row))
            continue
        if id_card in seen_card:
            errors.append(_error_item(
                excel_row, "文件内身份证号重复（首次出现在第 %d 行）" % seen_card[id_card],
                headers, row))
            continue
        seen_no[test_no] = excel_row
        seen_card[id_card] = excel_row

        # ---- 与系统内已有学生比对（测试号或身份证号任一相同）----
        matched = by_no.get(test_no) or by_card.get(id_card)
        if matched is None:
            valid.append(data)
            continue

        # 防误改：测试号相同，但身份证号与姓名都和系统不符 -> 疑似不是同一个学生
        if (matched["test_no"] == test_no and matched.get("id_card")
                and id_card and matched["id_card"] != id_card
                and not _names_equal(name, matched.get("name", ""))):
            errors.append(_error_item(
                excel_row, "测试号与系统相同，但身份证号和姓名都不一致，疑似不是同一学生，"
                "已拦截；如确属同一人请到【学生管理】手工修改", headers, row))
            continue

        diffs = helpers.compare_student_fields(matched, data)
        if not diffs:
            same.append({"row": excel_row, "student_id": matched["id"],
                         "test_no": test_no, "name": name})
            continue

        reason = "与系统已有信息不一致：%s" % helpers.diff_text(diffs)
        errors.append(_error_item(excel_row, reason, headers, row))
        differ.append({"row": excel_row, "student_id": matched["id"],
                       "system": dict(matched), "data": data, "diffs": diffs,
                       "reason": reason, "forced": forced})

    return {"valid": valid, "same": same, "differ": differ, "errors": errors,
            "total": total}


def commit_students(valid_rows):
    ok = 0
    ts = db.now_str()
    with db.get_conn() as conn:
        for r in valid_rows:
            try:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO students(test_no, name, id_card, gender,"
                    " class_name, grade, school, force_flag, force_reason,"
                    " created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (r["test_no"], r["name"], r.get("id_card", ""), r.get("gender", ""),
                     r.get("class_name", ""), r.get("grade", ""), r.get("school", ""),
                     1 if r.get("force_flag") else 0,
                     r.get("force_reason", "") if r.get("force_flag") else "",
                     ts, ts))
            except sqlite3.IntegrityError:
                continue          # 测试号或身份证号撞车（理论上已在校验阶段拦下）
            if cur.rowcount:
                ok += 1
    return ok


def apply_student_updates(rows):
    """
    以文件为准覆盖更新学生信息（整批）。
    rows: [{student_id, data}]，data 为 7 项归一化后的值。
    返回 {'updated': n, 'cascade_scores': n, 'force_cleared': n, 'skipped': [(test_no, reason)]}
    """
    updated = cascade = cleared = 0
    skipped = []
    ts = db.now_str()
    with db.get_conn() as conn:
        for item in rows:
            sid = item["student_id"]
            data = item["data"]
            old = conn.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
            if not old:
                skipped.append((data.get("test_no", ""), "学生已不存在"))
                continue
            # 日常考核的文件里没有测试号 -> 保持原测试号
            new_no = (data.get("test_no") or old["test_no"]).strip()
            new_card = data["id_card"]
            # 测试号不能与其他学生冲突
            if new_no != old["test_no"]:
                clash = conn.execute("SELECT test_no FROM students WHERE test_no=? AND id<>?",
                                     (new_no, sid)).fetchone()
                if clash:
                    skipped.append((new_no, "测试号已被其他学生使用"))
                    continue
            # 身份证不能与其他学生冲突
            if new_card and new_card != (old["id_card"] or ""):
                clash = conn.execute("SELECT test_no FROM students WHERE id_card=? AND id<>?",
                                     (new_card, sid)).fetchone()
                if clash:
                    skipped.append((new_no, "身份证号已被测试号 %s 使用" % clash["test_no"]))
                    continue
            # 身份证改对了就清除强行注册标记
            force_flag = old["force_flag"] or 0
            force_reason = old["force_reason"] or ""
            if force_flag and helpers.check_id_card(new_card, data["gender"]) == "":
                force_flag, force_reason = 0, ""
                cleared += 1
            conn.execute(
                "UPDATE students SET test_no=?, name=?, id_card=?, gender=?, class_name=?,"
                " grade=?, school=?, force_flag=?, force_reason=?, updated_at=? WHERE id=?",
                (new_no, data["name"], new_card, data["gender"], data["class_name"],
                 data["grade"], data["school"], force_flag, force_reason, ts, sid))
            updated += 1
            # 测试号变了 -> 成绩记录跟着改
            if new_no != old["test_no"]:
                cur = conn.execute("UPDATE scores SET test_no=? WHERE test_no=?",
                                   (new_no, old["test_no"]))
                cascade += cur.rowcount or 0
            # 身份证变了 -> 日常考核记录跟着改
            if new_card and new_card != (old["id_card"] or ""):
                conn.execute("UPDATE daily_scores SET id_card=? WHERE id_card=?",
                             (new_card, old["id_card"]))
    return {"updated": updated, "cascade_scores": cascade, "force_cleared": cleared,
            "skipped": skipped}


def validate_roster(path, progress_cb=None):
    """
    缺失成绩名单核查用的“学生名单”校验：
      * 7 项全必填
      * 按测试号或身份证号匹配系统学生
      * 与系统不一致（逐项比对 7 项）或系统内查不到 -> 进 errors（不参与核查）
    返回 {matched: [学生行], errors: [...], total: n}
    """
    headers, rows, first_row = read_table(path, progress_cb)
    mapping = _resolve_headers(headers, config.STUDENT_HEADER_ALIASES,
                               strict_required=REQUIRED_STUDENT_FIELDS,
                               required_names=config.STUDENT_COMPARE_LABELS)
    by_no = db.student_index_by_no()
    by_card = db.student_index_by_card()
    matched, errors = [], []
    total = len(rows)
    seen = set()

    for i, row in enumerate(rows):
        excel_row = first_row + 1 + i
        if progress_cb:
            progress_cb(i + 1, total, "正在核对名单第 %d/%d 行…" % (i + 1, total))

        def cell(field):
            idx = mapping.get(field)
            return row[idx] if idx is not None and idx < len(row) else ""

        raw = {f: cell(f) for f in config.STUDENT_COMPARE_FIELDS}
        if not any(helpers.clean_text(v) for v in raw.values()):
            continue
        blanks = [config.STUDENT_COMPARE_LABELS[f] for f in config.STUDENT_COMPARE_FIELDS
                  if not helpers.clean_text(raw[f])]
        if blanks:
            errors.append(_error_item(
                excel_row, "缺少信息：%s（7 项必填）" % "、".join(blanks), headers, row))
            continue

        test_no = helpers.clean_text(raw["test_no"])
        id_card = helpers.normalize_id_card(raw["id_card"])
        stu = by_no.get(test_no) or by_card.get(id_card)
        if stu is None:
            errors.append(_error_item(
                excel_row, "系统内查不到该学生（测试号 %s / 身份证号 %s）"
                % (test_no, helpers.mask_id_card(id_card) or "空"), headers, row))
            continue
        diffs = helpers.compare_student_fields(stu, raw)
        if diffs:
            errors.append(_error_item(
                excel_row, "与系统信息不一致：%s" % helpers.diff_text(diffs), headers, row))
            continue
        if stu["test_no"] in seen:
            errors.append(_error_item(
                excel_row, "名单内该学生重复出现（测试号 %s）" % stu["test_no"],
                headers, row))
            continue
        seen.add(stu["test_no"])
        matched.append(dict(stu))
    return {"matched": matched, "errors": errors, "total": total}


# ==================== 专项技能体测导入（V4.1.0） ====================
def validate_skill(path, exam_date, progress_cb=None):
    """
    专项技能体测校验：
      * 身份证号、姓名、年级、专项技能体测得分 必填（免考可选）
      * 按身份证号匹配学生，校验姓名、年级是否与系统一致
      * 考试时间必须落在该生初三下学期（3~8 月），否则拦截
      * 每人一条：库里已有记录 -> conflicts（覆盖/跳过由界面选）
    返回 {valid, conflicts, errors, total}
    """
    headers, rows, first_row = read_table(path, progress_cb)
    mapping = _resolve_headers(headers, config.SKILL_HEADER_ALIASES,
                               strict_required=("id_card", "name", "grade", "score"),
                               required_names={"id_card": "身份证号", "name": "姓名",
                                               "grade": "年级",
                                               "score": config.SKILL_SCORE_LABEL})
    by_card = db.student_index_by_card()
    already = db.skill_existing_cards()
    valid, conflicts, errors = [], [], []
    total = len(rows)
    seen = set()

    for i, row in enumerate(rows):
        excel_row = first_row + 1 + i
        if progress_cb:
            progress_cb(i + 1, total, "正在校验第 %d/%d 行…" % (i + 1, total))

        def cell(field):
            idx = mapping.get(field)
            return row[idx] if idx is not None and idx < len(row) else ""

        card = helpers.normalize_id_card(cell("id_card"))
        name = helpers.clean_text(cell("name"))
        grade_raw = helpers.clean_text(cell("grade"))
        score = helpers.clean_text(cell("score"))
        exempt = helpers.clean_text(cell("exempt"))
        if not card and not name:
            continue
        blanks = []
        if not card:
            blanks.append("身份证号")
        if not name:
            blanks.append("姓名")
        if not grade_raw:
            blanks.append("年级")
        if not score:
            blanks.append(config.SKILL_SCORE_LABEL)
        if blanks:
            errors.append(_error_item(
                excel_row, "缺少信息：%s" % "、".join(blanks), headers, row))
            continue
        card_err = helpers.check_id_card(card)
        if card_err:
            errors.append(_error_item(excel_row, card_err, headers, row))
            continue
        if card in seen:
            errors.append(_error_item(excel_row, "文件内身份证号重复", headers, row))
            continue
        seen.add(card)

        stu = by_card.get(card)
        if stu is None:
            errors.append(_error_item(
                excel_row, "身份证号 %s 在学生库中不存在，请先建档"
                % helpers.mask_id_card(card), headers, row))
            continue
        if not _names_equal(name, stu.get("name", "")):
            errors.append(_error_item(
                excel_row, "姓名与系统不一致（系统：%s，文件：%s）"
                % (stu.get("name", ""), name), headers, row))
            continue
        grade = helpers.normalize_grade(grade_raw)
        if not grade:
            errors.append(_error_item(
                excel_row, "年级「%s」写法不对，请填「2023级」这种写法" % grade_raw,
                headers, row))
            continue
        if grade != helpers.normalize_grade(stu.get("grade")):
            errors.append(_error_item(
                excel_row, "年级与系统不一致（系统：%s，文件：%s）"
                % (helpers.grade_display(stu.get("grade")), grade_raw), headers, row))
            continue

        stage = helpers.stage_of(stu.get("grade"), exam_date)
        semester = helpers.semester_of(exam_date)
        if stage != "初三" or semester != "下学期":
            errors.append(_error_item(
                excel_row, "考试时间 %s 不在该生初三下学期（3~8 月），已拦截"
                % helpers.format_exam_date(exam_date), headers, row))
            continue

        rec = {"id_card": card, "test_no": stu.get("test_no", ""),
               "name": stu.get("name", ""), "school": stu.get("school", ""),
               "class_name": stu.get("class_name", ""),
               "gender": stu.get("gender", ""), "grade": helpers.normalize_grade(
                   stu.get("grade")),
               "exam_date": exam_date, "score": score, "exempt": exempt,
               "_row": excel_row}
        if card in already:
            conflicts.append(rec)
        else:
            valid.append(rec)

    return {"valid": valid, "conflicts": conflicts, "errors": errors, "total": total}


def commit_skill(valid_rows, conflict_rows, overwrite=True, progress_cb=None):
    rows = list(valid_rows)
    skipped = 0
    if conflict_rows:
        if overwrite:
            rows.extend(conflict_rows)
        else:
            skipped = len(conflict_rows)
    if progress_cb:
        progress_cb(1, 1, "正在写入数据库…")
    ins, upd, skip = db.upsert_skill(rows, overwrite=overwrite)
    return ins, upd, skipped + skip


# ==================== 体测成绩导入 ====================
def _build_score_alias():
    aliases = {col: [header] for col, header in config.SCORE_COLUMN_TO_HEADER.items()}
    aliases["exempt"] = ["免考", "免试", "免考项目", "是否免考"]
    # 备注：描述本次成绩的特殊情况（缓考、补测、器材故障等）
    aliases["remark"] = ["备注", "说明", "情况说明", "特殊情况", "备注说明"]
    aliases["total_score"] = ["总得分", "总分", "总成绩", "合计得分"]
    aliases["total_level"] = ["总分评价", "总分等级", "等级", "评价"]
    aliases["bmi"] = ["身高体重", "BMI", "体重指数"]
    aliases["bmi_score"] = ["身高体重得分", "BMI得分"]
    aliases["vital_capacity"] = ["肺活量", "肺活量(ml)", "肺活量(毫升)"]
    aliases["sit_reach"] = ["坐位体前屈", "坐位体前屈(cm)"]
    aliases["standing_jump"] = ["立定跳远", "立定跳远(cm)"]
    aliases["sit_up"] = ["仰卧起坐", "仰卧起坐(个)"]
    aliases["pull_up"] = ["引体向上", "引体向上(个)"]
    aliases["run_50m"] = ["50米跑", "50米跑(秒)", "50米"]
    aliases["run_800m"] = ["800米跑", "800米跑(分秒)", "800米"]
    aliases["run_1000m"] = ["1000米跑", "1000米跑(分秒)", "1000米"]
    return aliases


def _resolve_score_headers(headers):
    norm = [helpers.normalize_header(h) for h in headers]
    aliases = _build_score_alias()
    mapping = {}
    for field, alias_list in aliases.items():
        for alias in alias_list:
            target = helpers.normalize_header(alias)
            if target in norm:
                mapping[field] = norm.index(target)
                break
        if field in mapping:
            continue
        best = None
        for alias in alias_list:
            target = helpers.normalize_header(alias)
            for i, h in enumerate(norm):
                if h and target and h.startswith(target):
                    if best is None or len(h) < len(norm[best]):
                        best = i
        if best is not None:
            mapping[field] = best
    extra = _resolve_headers(headers, {
        "test_no": config.SCORE_EXTRA_ALIASES["test_no"],
        "id_card": config.SCORE_EXTRA_ALIASES["id_card"],
        "name": config.SCORE_EXTRA_ALIASES["name"],
    })
    if "test_no" not in extra and "id_card" not in extra:
        raise ImportError_("成绩表缺少【测试号】或【身份证号】列，无法与学生库匹配。")
    mapping.update(extra)
    if not any(c in mapping for c in config.SCORE_COLUMNS):
        raise ImportError_("没有识别到任何成绩列，请检查表头是否与模板一致。")
    return mapping


def validate_scores(path, exam_date, progress_cb=None):
    """
    校验体测成绩。exam_date: YYYY-MM
    返回 {valid, conflicts, errors, total, matched_fields}
    """
    headers, rows, first_row = read_table(path, progress_cb)
    mapping = _resolve_score_headers(headers)
    by_no = db.student_index_by_no()
    by_card = db.student_index_by_card()
    already = db.existing_pairs(exam_date)
    occupied = db.occupied_stages()
    valid, conflicts, errors = [], [], []
    total = len(rows)

    for i, row in enumerate(rows):
        excel_row = first_row + 1 + i
        if progress_cb and (i + 1) % 10 == 0:
            progress_cb(i + 1, total, "正在校验第 %d/%d 行…" % (i + 1, total))

        def cell(field):
            idx = mapping.get(field)
            return helpers.clean_text(row[idx]) if idx is not None and idx < len(row) else ""

        file_no = cell("test_no")
        file_card = helpers.normalize_id_card(cell("id_card"))
        file_name = cell("name")
        if not file_no and not file_card:
            errors.append(_error_item(excel_row, "测试号与身份证号都为空，无法匹配学生",
                                      headers, row))
            continue

        stu = by_no.get(file_no) if file_no else None
        match_by = "测试号"
        if stu is None and file_card:
            stu = by_card.get(file_card)
            match_by = "身份证号"
        if stu is None:
            key = file_no or file_card
            errors.append(_error_item(
                excel_row, "%s %s 在学生库中不存在，请先导入该学生" % (match_by, key),
                headers, row))
            continue
        # 姓名一致性校验
        if file_name and not _names_equal(file_name, stu.get("name", "")):
            errors.append(_error_item(
                excel_row, "姓名与系统不一致（系统：%s，文件：%s），请核对是否同一学生"
                % (stu.get("name", ""), file_name), headers, row))
            continue
        # 身份证一致性校验（按测试号匹配且文件带身份证号时）
        if match_by == "测试号" and file_card and stu.get("id_card") \
                and file_card != stu["id_card"]:
            errors.append(_error_item(
                excel_row, "身份证号与系统不一致（系统：%s，文件：%s）"
                % (helpers.mask_id_card(stu["id_card"]), helpers.mask_id_card(file_card)),
                headers, row))
            continue

        state, stage = helpers.stage_state(stu.get("grade"), exam_date)
        if state == "unset":
            errors.append(_error_item(
                excel_row, "该生未填年级（应填 2023级），无法标注时期", headers, row))
            continue
        if state == "out":
            errors.append(_error_item(
                excel_row, "考试日期超出该生初中阶段（%s：%s），已拦截"
                % (helpers.grade_display(stu.get("grade")),
                   helpers.grade_range_text(stu.get("grade"))), headers, row))
            continue

        # 一个时期只允许一条体测成绩（初中三年共三条）；
        # 留级后改年级再导入同一时期，就会在这里被拦下
        used = occupied.get(stu["test_no"], {})
        if stage in used and used[stage] != exam_date:
            errors.append(_error_item(
                excel_row, "该生%s已有成绩（%s），同一时期只能有一条体测成绩；"
                "如确需替换，请先到【体测维护】删除旧记录再导入"
                % (stage, helpers.format_exam_date(used[stage])), headers, row))
            continue

        rec = {"test_no": stu["test_no"], "exam_date": exam_date, "stage": stage}
        has_value = False
        for col in config.SCORE_COLUMNS:
            val = cell(col)
            rec[col] = val
            if val:
                has_value = True
        if not has_value:
            errors.append(_error_item(excel_row, "该行没有任何成绩数据", headers, row))
            continue

        rec.update({"_name": stu.get("name", ""), "_school": stu.get("school", ""),
                    "_row": excel_row})
        used.setdefault(stage, exam_date)      # 同文件内同学生再出现即视为重复占用
        occupied[stu["test_no"]] = used
        if stu["test_no"] in already:
            conflicts.append(rec)
        else:
            valid.append(rec)

    return {
        "valid": valid, "conflicts": conflicts, "errors": errors, "total": total,
        "matched_fields": [c for c in config.SCORE_COLUMNS if c in mapping],
    }


def commit_scores(valid_rows, conflict_rows, overwrite=True, exam_date="",
                  progress_cb=None):
    rows = list(valid_rows)
    skipped = 0
    if conflict_rows:
        if overwrite:
            rows.extend(conflict_rows)
        else:
            skipped = len(conflict_rows)
    clean = []
    for r in rows:
        item = {"test_no": r.get("test_no", ""),
                "exam_date": r.get("exam_date") or exam_date}
        for col in config.SCORE_COLUMNS:
            item[col] = r.get(col, "")
        clean.append(item)
    if progress_cb:
        progress_cb(1, 1, "正在写入数据库…")
    ins, upd, db_skip = db.upsert_scores(clean, overwrite=overwrite, exam_date=exam_date)
    return ins, upd, skipped + db_skip


# ==================== 日常参与情况考核导入 ====================
# 日常考核要比对的 6 项（文件里没有测试号）
DAILY_COMPARE_FIELDS = ["school", "class_name", "id_card", "name", "gender", "grade"]


def validate_daily(path, exam_date, progress_cb=None):
    """
    日常考核成绩校验（V3.0.0）：
      * 学校、班级、身份证号、姓名、性别、年级、日常考核成绩 7 项必填（备注可选）
      * 按身份证号匹配学生，并逐项比对 学校/班级/身份证号/姓名/性别/年级
      * 不一致的进 differ（可由用户选择“以文件为准更新学生信息”），同时进异常表
    返回 {valid, conflicts, differ, errors, total, semester}
    """
    headers, rows, first_row = read_table(path, progress_cb)
    required = ("school", "class_name", "id_card", "name", "gender", "grade", "score")
    mapping = _resolve_headers(headers, config.DAILY_HEADER_ALIASES,
                               strict_required=required,
                               required_names={"school": "学校", "class_name": "班级",
                                               "id_card": "身份证号", "name": "姓名",
                                               "gender": "性别", "grade": "年级",
                                               "score": config.DAILY_SCORE_LABEL})
    by_card = db.student_index_by_card()
    already = db.daily_existing_cards(exam_date)
    semester = helpers.semester_of(exam_date)
    valid, conflicts, differ, errors = [], [], [], []
    total = len(rows)
    seen = {}

    for i, row in enumerate(rows):
        excel_row = first_row + 1 + i
        if progress_cb and (i + 1) % 10 == 0:
            progress_cb(i + 1, total, "正在校验第 %d/%d 行…" % (i + 1, total))

        def cell(field):
            idx = mapping.get(field)
            return row[idx] if idx is not None and idx < len(row) else ""

        raw = {f: cell(f) for f in required if f != "score"}
        card = helpers.normalize_id_card(raw["id_card"])
        name = helpers.clean_text(raw["name"])
        score = helpers.clean_text(cell("score"))
        if not card and not name and not score:
            continue
        blanks = [label for f, label in (("school", "学校"), ("class_name", "班级"),
                                         ("id_card", "身份证号"), ("name", "姓名"),
                                         ("gender", "性别"), ("grade", "年级"),
                                         ("score", config.DAILY_SCORE_LABEL))
                  if f != "score" and not helpers.clean_text(raw[f])
                  or (f == "score" and not score)]
        if blanks:
            errors.append(_error_item(
                excel_row, "缺少信息：%s（7 项必填）" % "、".join(blanks), headers, row))
            continue
        card_err = helpers.check_id_card(card)
        if card_err:
            errors.append(_error_item(excel_row, card_err, headers, row))
            continue
        if card in seen:
            errors.append(_error_item(
                excel_row, "文件内身份证号重复（首次出现在第 %d 行）" % seen[card],
                headers, row))
            continue
        seen[card] = excel_row
        stu = by_card.get(card)
        if stu is None:
            errors.append(_error_item(
                excel_row, "身份证号 %s 在学生库中不存在，请先建档"
                % helpers.mask_id_card(card), headers, row))
            continue

        file_data = {"school": helpers.clean_text(raw["school"]),
                     "class_name": helpers.clean_text(raw["class_name"]),
                     "id_card": card, "name": name,
                     "gender": helpers.normalize_gender(raw["gender"]),
                     "grade": helpers.normalize_grade(raw["grade"])}
        diffs = helpers.compare_student_fields(stu, file_data,
                                               fields=DAILY_COMPARE_FIELDS)
        if diffs:
            reason = "与系统信息不一致：%s" % helpers.diff_text(diffs)
            errors.append(_error_item(excel_row, reason, headers, row))
            differ.append({"row": excel_row, "student_id": stu["id"],
                           "system": dict(stu), "data": file_data, "diffs": diffs,
                           "score": score, "remark": helpers.clean_text(cell("remark")),
                           "reason": reason})
            continue

        state, stage = helpers.stage_state(stu.get("grade"), exam_date)
        if state == "unset":
            errors.append(_error_item(
                excel_row, "该生未填年级（应填 2023级），无法标注年级学期", headers, row))
            continue
        if state == "out":
            errors.append(_error_item(
                excel_row, "成绩上传时间超出该生初中阶段（%s：%s），已拦截"
                % (helpers.grade_display(stu.get("grade")),
                   helpers.grade_range_text(stu.get("grade"))), headers, row))
            continue

        rec = {
            "id_card": stu.get("id_card", "") or card,
            "test_no": stu.get("test_no", ""),
            "name": stu.get("name", "") or name,
            "school": stu.get("school", ""),
            "class_name": stu.get("class_name", ""),
            "gender": stu.get("gender", ""),
            "exam_date": exam_date, "grade": helpers.normalize_grade(stu.get("grade")),
            "stage": stage,
            "semester": semester, "item": config.DAILY_SCORE_LABEL,
            "score": score, "remark": helpers.clean_text(cell("remark")),
            "_row": excel_row,
        }
        if card in already:
            conflicts.append(rec)
        else:
            valid.append(rec)

    return {"valid": valid, "conflicts": conflicts, "differ": differ, "errors": errors,
            "total": total, "semester": semester}


def daily_records_from_diffs(diffs, exam_date):
    """覆盖更新学生信息后，把这些行转成可入库的日常考核记录。"""
    semester = helpers.semester_of(exam_date)
    out = []
    for d in diffs:
        data = d["data"]
        stage = helpers.stage_of(data["grade"], exam_date)
        if not stage:
            continue
        out.append({
            "id_card": data["id_card"], "test_no": d["system"].get("test_no", ""),
            "name": data["name"], "school": data["school"],
            "class_name": data["class_name"], "gender": data["gender"],
            "exam_date": exam_date, "grade": data["grade"], "stage": stage,
            "semester": semester, "item": config.DAILY_SCORE_LABEL,
            "score": d["score"], "remark": d.get("remark", ""), "_row": d["row"],
        })
    return out


def commit_daily(valid_rows, conflict_rows, overwrite=True, progress_cb=None):
    rows = list(valid_rows)
    skipped = 0
    if conflict_rows:
        if overwrite:
            rows.extend(conflict_rows)
        else:
            skipped = len(conflict_rows)
    if progress_cb:
        progress_cb(1, 1, "正在写入数据库…")
    ins, upd, db_skip = db.upsert_daily(rows, overwrite=overwrite)
    return ins, upd, skipped + db_skip
