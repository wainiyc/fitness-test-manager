# -*- coding: utf-8 -*-
"""
ui/reports.py —— 报表导出中心（V1.5.0）
------------------------------------------------------------------
统一出口：五类标准 Excel 报表 + 日常考核成绩表 + 导入模板。
筛选条件里的"考试"为考试日期（年月），由 scores.exam_date 提供。
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox

import config
import db
from ui import widgets as W
from utils import exporter, helpers, importer

C = config.COLORS
F = config.font


class ReportsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.combos = {}
        self._date_map = {"全部考试": ""}
        self._build()
        self.on_show()

    # ---------- 界面 ----------
    def _build(self):
        self.scroll = W.ScrollFrame(self, bg=C["bg"])
        self.scroll.pack(fill="both", expand=True)
        wrap = tk.Frame(self.scroll.inner, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        head = tk.Frame(wrap, bg=C["bg"])
        head.pack(fill="x")
        W.SectionHeader(head, "报表导出", "生成规范排版的 Excel 报表，可直接打印或上报",
                        bg=C["bg"]).pack(side="left", anchor="w")
        W.make_button(head, "打开导出目录", self._open_dir, kind="ghost", size=10,
                      pady=7).pack(side="right")

        W.label(wrap, "导出文件默认保存在：%s" % config.EXPORT_DIR, size=9,
                color=C["text_mute"], bg=C["bg"]).pack(anchor="w", pady=(6, 12))

        grid = tk.Frame(wrap, bg=C["bg"])
        grid.pack(fill="both", expand=True)
        for i in range(3):
            grid.columnconfigure(i, weight=1, uniform="rep")

        cards = [
            ("汇", "blue", "学生成绩汇总表",
             "按考试日期横向对比（含所属年级），总览 + 分项两个工作表。",
             self._export_summary, [("school_summary", "学校", "全部学校")]),
            ("明", "green", "成绩明细表",
             "某校/某年级/某次考试的完整明细，原样列出全部成绩列。",
             self._export_detail,
             [("school_detail", "学校", "全部学校"), ("grade_detail", "年级", "全部年级"),
              ("exam_detail", "考试", "全部考试")]),
            ("均", "orange", "各项目平均分统计表",
             "各项目平均分、最高/最低分，含等级率页与分学校对比。",
             self._export_avg,
             [("school_avg", "学校", "全部学校"), ("grade_avg", "年级", "全部年级"),
              ("exam_avg", "考试", "全部考试")]),
            ("日", "purple", "日常考核成绩表",
             "日常参与情况考核成绩，一人一行、按学期展开。",
             self._export_daily,
             [("school_daily", "学校", "全部学校"), ("grade_daily", "年级", "全部年级"),
              ("exam_daily", "上传时间", "全部考试")]),
            ("免", "teal", "缺考/免试/残疾名单",
             "按考试列出缺考学生与免考标记学生，便于补测登记。",
             self._export_missing,
             [("school_missing", "学校", "全部学校"),
              ("grade_missing", "年级", "全部年级"),
              ("exam_missing", "考试", "全部考试")]),
            ("误", "red", "异常数据表",
             "导出最近一次导入产生的异常数据（含异常原因备注）。",
             self._export_errors, []),
            ("强", "orange", "强行注册名单",
             "身份证校验不通过但被放行注册的学生，需尽快核实补正。",
             self._export_forced, [("school_forced", "学校", "全部学校")]),
            ("考", "purple", "中考成绩报表",
             "一人一行：三年体测 + 专项技能 + 五次日常考核，自动算出合计与缺失项。",
             self._export_zhongkao,
             [("school_zkh", "学校", "全部学校"), ("grade_zkh", "年级", "全部年级")]),
        ]

        for idx, (char, tone, title, desc, cmd, filters) in enumerate(cards):
            card = tk.Frame(grid, bg=C["card"], highlightthickness=1,
                            highlightbackground=C["border"])
            card.grid(row=idx // 3, column=idx % 3, sticky="nsew", padx=6, pady=6)
            body = tk.Frame(card, bg=C["card"])
            body.pack(fill="both", expand=True, padx=16, pady=16)

            top = tk.Frame(body, bg=C["card"])
            top.pack(fill="x")
            W.icon_badge(top, char, tone, size=36).pack(side="left")
            W.label(top, title, size=11, bold=True).pack(side="left", padx=10)
            W.label(body, desc, size=9, color=C["text_mute"], wraplength=280,
                    justify="left").pack(anchor="w", pady=(10, 8))

            for key, label, default in filters:
                row = tk.Frame(body, bg=C["card"])
                row.pack(fill="x", pady=2)
                W.label(row, label, size=9, color=C["text_sub"], bg=C["card"],
                        width=5, anchor="w").pack(side="left")
                var = tk.StringVar(value=default)
                combo = W.make_combo(row, [default], var, width=14)
                combo.pack(side="left", fill="x", expand=True)
                self.combos.setdefault(key, []).append((combo, var, default))

            W.make_button(body, "导出 Excel", cmd, kind="primary", size=10,
                          pady=7).pack(fill="x", pady=(10, 0))

        # 缺失成绩名单（需勾选检查项，单独一张卡片）
        gap_card = tk.Frame(grid, bg=C["card"], highlightthickness=1,
                            highlightbackground=C["border"])
        gap_card.grid(row=len(cards) // 3, column=len(cards) % 3, sticky="nsew",
                      padx=6, pady=6)
        gap_body = tk.Frame(gap_card, bg=C["card"])
        gap_body.pack(fill="both", expand=True, padx=16, pady=16)
        gap_top = tk.Frame(gap_body, bg=C["card"])
        gap_top.pack(fill="x")
        W.icon_badge(gap_top, "缺", "teal", size=36).pack(side="left")
        W.label(gap_top, "缺失成绩名单", size=11, bold=True).pack(side="left", padx=10)
        W.label(gap_body,
                "选学校/年级，勾选应完成的成绩项，导出缺这些成绩的学生名单。"
                "成绩为 0 视作已存在，为空视作缺失。",
                size=9, color=C["text_mute"], wraplength=280,
                justify="left").pack(anchor="w", pady=(10, 6))
        W.label(gap_body, "完整档案 = 3 次体测 + 5 次日常考核 + 1 次专项技能体测",
                size=9, color=C["text_mute"], wraplength=280,
                justify="left").pack(anchor="w")
        W.make_button(gap_body, "选择检查项并导出", self._open_gap_dialog,
                      kind="primary", size=10, pady=7).pack(fill="x", pady=(10, 0))

        tpl = W.Card(wrap, padding=16)
        tpl.pack(fill="x", pady=(14, 8))
        W.label(tpl.body, "导入模板下载", size=12, bold=True).pack(anchor="w")
        W.label(tpl.body, "用标准模板填写数据，可避免表头无法识别、列错位等问题。",
                size=9, color=C["text_mute"]).pack(anchor="w", pady=(4, 10))
        row = tk.Frame(tpl.body, bg=C["card"])
        row.pack(fill="x")
        W.make_button(row, "学生名单模板", lambda: self._template("student"),
                      kind="ghost", size=9, pady=6).pack(side="left")
        W.make_button(row, "体测成绩模板", lambda: self._template("score"),
                      kind="ghost", size=9, pady=6).pack(side="left", padx=10)
        W.make_button(row, "日常考核模板", lambda: self._template("daily"),
                      kind="ghost", size=9, pady=6).pack(side="left")

    # ---------- 数据 ----------
    def on_show(self):
        self._refresh_combos()

    def _refresh_combos(self):
        schools = ["全部学校"] + db.distinct_values("school")
        grades = ["全部年级"] + db.distinct_values("grade")
        self._date_map = {"全部考试": ""}
        for d in db.list_exam_dates():
            self._date_map[helpers.format_exam_date(d)] = d
        exams = ["全部考试"] + list(self._date_map.keys())[1:]
        # 日常考核有自己的上传时间，不能跟体测考试日期混用
        self._daily_date_map = {"全部考试": ""}
        for d in db.list_daily_dates():
            self._daily_date_map[helpers.format_exam_date(d)] = d
        daily_exams = ["全部考试"] + list(self._daily_date_map.keys())[1:]
        for key, items in self.combos.items():
            # 键的格式是 "<基础项>_<卡片>"，例如 grade_daily / school_zkh / exam_detail
            base = key.split("_", 1)[0]
            if key == "exam_daily":
                values = daily_exams          # 日常考核用自己的上传时间
            elif base == "school":
                values = schools
            elif base == "grade":
                values = grades
            else:
                values = exams
            for combo, var, default in items:
                combo.configure(values=values)
                if var.get() not in values:
                    var.set(default)

    def _values_for(self, tail, schools, grades, exams):
        if tail == "school":
            return schools
        if tail == "grade":
            return grades
        return exams

    def _val(self, key, default):
        items = self.combos.get(key, [])
        return items[0][1].get() if items else default

    def _filters(self, prefix):
        """每张卡片有自己的筛选键（school_xxx / grade_xxx / exam_xxx），互不串值。"""
        school = self._val("school_" + prefix, "全部学校")
        grade = self._val("grade_" + prefix, "全部年级")
        exam = self._val("exam_" + prefix, "全部考试")
        return ("" if school == "全部学校" else school,
                "" if grade == "全部年级" else grade,
                self._date_map.get(exam, ""))

    def _open_dir(self):
        config.ensure_dirs()
        helpers.open_in_explorer(config.EXPORT_DIR)

    def _ask_path(self, filename):
        return filedialog.asksaveasfilename(
            parent=self, title="保存报表", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR, initialfile=filename,
            filetypes=[("Excel 文件", "*.xlsx")])

    # ---------- 各类导出 ----------
    def _run_export(self, title, func):
        """后台线程生成 Excel，带进度框，避免导出时界面像卡死一样没反应。"""
        def work(cb):
            cb(1, 2, "正在生成 Excel…")
            out = func()
            cb(2, 2, "完成")
            return out

        def done(out):
            self._done(out)

        W.run_with_progress(self, title, work, on_done=done,
                            on_error=lambda e: messagebox.showerror("导出失败", str(e),
                                                                    parent=self),
                            message="正在生成 Excel，请稍候…")

    def _export_summary(self):
        school, _, _ = self._filters("summary")
        path = self._ask_path("学生成绩汇总_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出学生成绩汇总表",
                         lambda: exporter.export_student_summary(
                             path, schools=[school] if school else None))

    def _export_detail(self):
        school, grade, year = self._filters("detail")
        name = "成绩明细_%s%s%s.xlsx" % (school or "全县", grade or "",
                                       ("_" + helpers.format_exam_date(year)) if year else "")
        path = self._ask_path(name)
        if not path:
            return
        self._run_export("正在导出成绩明细表",
                         lambda: exporter.export_detail(path, school=school, grade=grade,
                                                        exam_date=year))

    def _export_avg(self):
        school, grade, year = self._filters("avg")
        path = self._ask_path("项目平均分统计_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出平均分统计表",
                         lambda: exporter.export_avg_stats(path, school=school, grade=grade,
                                                           exam_date=year, by_school=True))

    def _export_missing(self):
        school, grade, year = self._filters("missing")
        if not year and not W.confirm(
                self, "还没选考试日期",
                "缺考名单是按某一次考试统计的。\n\n"
                "现在没有选考试日期，本次只会导出「免考 / 免试 / 残疾 / 休学 / 转学」"
                "标记的学生，缺考部分不统计。\n\n继续导出吗？"):
            return
        path = self._ask_path("缺考免试名单_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出缺考名单",
                         lambda: exporter.export_missing_list(path, school=school,
                                                              grade=grade, exam_date=year))

    def _export_daily(self):
        school = self._val("school_daily", "全部学校")
        school = "" if school == "全部学校" else school
        grade = self._val("grade_daily", "全部年级")
        grade = "" if grade == "全部年级" else grade
        exam_label = self._val("exam_daily", "全部考试")
        exam_date = getattr(self, "_daily_date_map", {}).get(exam_label, "")
        path = self._ask_path("日常考核成绩_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出日常考核成绩表",
                         lambda: exporter.export_daily(path, school=school,
                                                       exam_date=exam_date, grade=grade))

    def _export_forced(self):
        school, _, _ = self._filters("forced")
        path = self._ask_path("强行注册名单_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出强行注册名单",
                         lambda: exporter.export_forced_list(path, school=school))

    def _export_zhongkao(self):
        school = self._val("school_zkh", "全部学校")
        school = "" if school == "全部学校" else school
        grade = self._val("grade_zkh", "全部年级")
        grade = "" if grade == "全部年级" else grade
        path = self._ask_path("中考成绩报表_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出中考成绩报表",
                         lambda: exporter.export_zhongkao(path, school=school,
                                                           grade=grade))

    def _export_errors(self):
        errors = getattr(self.app, "last_import_errors", None)
        if not errors:
            messagebox.showinfo(
                "暂无异常记录",
                "最近一次导入没有异常，或还没有执行过导入。\n\n"
                "导入时若发现异常行，系统会自动弹出导出异常数据表。", parent=self)
            return
        path = self._ask_path("导入异常数据_%s.xlsx" % helpers.timestamp())
        if not path:
            return
        self._run_export("正在导出异常数据表",
                         lambda: exporter.write_error_report(errors, path,
                                                             title="导入异常数据"))

    def _template(self, kind):
        names = {"student": "学生名单导入模板.xlsx", "score": "成绩导入模板.xlsx",
                 "daily": "日常考核成绩导入模板.xlsx"}
        try:
            path = helpers.unique_path(config.TEMPLATE_DIR, names.get(kind, "导入模板.xlsx"))
            exporter.write_import_template(kind, path)
        except Exception as exc:
            messagebox.showerror("生成失败", str(exc), parent=self)
            return
        W.toast(self, "模板已生成")
        helpers.open_in_explorer(path)

    def _open_gap_dialog(self):
        ArchiveGapDialog(self)

    def _done(self, path):
        W.toast(self, "导出成功")
        if W.confirm(self, "导出完成", "报表已保存到：\n%s\n\n是否立即打开？" % path):
            helpers.open_in_explorer(path)


# ==================== 缺失成绩名单对话框（V2.1.2） ====================
class ArchiveGapDialog(tk.Toplevel):
    """
    勾选“应完成的成绩项”，导出缺少这些成绩的学生名单。
    检查项来自 config.ARCHIVE_ITEMS：
      体测成绩 3 项（初一/初二/初三时期）+ 日常考核 5 项（初一上/下、初二上/下、初三上）
    """

    def __init__(self, page):
        parent = page
        super().__init__(parent)
        self.page = page
        self.title("导出缺失成绩名单")
        self.configure(bg=C["bg"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=20, pady=18)

        W.SectionHeader(wrap, "缺失成绩名单",
                        "勾选应完成的成绩项，导出缺少这些成绩的学生",
                        bg=C["bg"]).pack(fill="x")

        body = W.Card(wrap, padding=16)
        body.pack(fill="both", expand=True, pady=(10, 0))
        inner = body.body

        # ---- 筛选 ----
        row = tk.Frame(inner, bg=C["card"])
        row.pack(fill="x")
        W.label(row, "学校", size=10, color=C["text_sub"]).pack(side="left")
        self.school_var = tk.StringVar(value="全部学校")
        self.school_combo = W.make_combo(
            row, ["全部学校"] + db.distinct_values("school"), self.school_var, width=18)
        self.school_combo.pack(side="left", padx=(8, 20), ipady=2)
        W.label(row, "年级", size=10, color=C["text_sub"]).pack(side="left")
        self.grade_var = tk.StringVar(value="全部年级")
        self.grade_combo = W.make_combo(
            row, ["全部年级"] + db.distinct_values("grade"), self.grade_var, width=12)
        self.grade_combo.pack(side="left", padx=(8, 0), ipady=2)

        # ---- 名单文件（可选） ----
        roster_row = tk.Frame(inner, bg=C["card"])
        roster_row.pack(fill="x", pady=(12, 0))
        W.label(roster_row, "名单文件", size=10, color=C["text_sub"]).pack(side="left")
        self.roster_path = ""
        W.make_button(roster_row, "选择名单文件（可选）", self._choose_roster,
                      kind="ghost", size=9, pady=4).pack(side="left", padx=(8, 10))
        self.roster_label = W.label(roster_row, "未选择（按上面学校/年级筛选）", size=9,
                                    color=C["text_mute"], bg=C["card"])
        self.roster_label.pack(side="left")
        W.label(inner, "上传名单时只核查名单里的学生；名单需含 测试号、姓名、身份证号、"
                       "性别、班级、年级、学校 7 列（全部必填），查不到或与系统不一致的"
                       "会写入「名单异常」工作表且不参与核查。",
                size=9, color=C["text_mute"], wraplength=560,
                justify="left").pack(anchor="w", pady=(6, 0))

        # ---- 体测成绩 ----
        W.label(inner, "体测成绩（3 次）", size=10, bold=True).pack(anchor="w",
                                                                  pady=(14, 4))
        sport_row = tk.Frame(inner, bg=C["card"])
        sport_row.pack(fill="x")
        self.vars = {}
        for item in config.ARCHIVE_ITEMS:
            if item["kind"] != "sport":
                continue
            var = tk.BooleanVar(value=True)
            self.vars[item["key"]] = var
            W.make_check(sport_row, item["label"], var, bg=C["card"]).pack(
                side="left", padx=(0, 18))

        # ---- 日常考核 ----
        W.label(inner, "日常考核成绩（5 次：初一上/下、初二上/下、初三上）", size=10,
                bold=True).pack(
            anchor="w", pady=(12, 4))
        daily_grid = tk.Frame(inner, bg=C["card"])
        daily_grid.pack(fill="x")
        daily_items = [it for it in config.ARCHIVE_ITEMS if it["kind"] == "daily"]
        cols = max(len(daily_items), 1)
        for i in range(cols):
            daily_grid.columnconfigure(i, weight=1, uniform="gapd")
        for idx, item in enumerate(daily_items):
            var = tk.BooleanVar(value=True)
            self.vars[item["key"]] = var
            W.make_check(daily_grid, item["label"], var, bg=C["card"]).grid(
                row=idx // cols, column=idx % cols, sticky="w", pady=2)

        # ---- 专项技能 ----
        skill_items = [it for it in config.ARCHIVE_ITEMS if it["kind"] == "skill"]
        if skill_items:
            W.label(inner, "专项技能体测（1 次，初三下学期）", size=10,
                    bold=True).pack(anchor="w", pady=(12, 4))
            skill_row = tk.Frame(inner, bg=C["card"])
            skill_row.pack(fill="x")
            for item in skill_items:
                var = tk.BooleanVar(value=True)
                self.vars[item["key"]] = var
                W.make_check(skill_row, item["label"], var, bg=C["card"]).pack(
                    side="left", padx=(0, 18))

        # ---- 快捷选择 ----
        quick = tk.Frame(inner, bg=C["card"])
        quick.pack(fill="x", pady=(12, 0))
        W.make_button(quick, "全选", lambda: self._set_all(True), kind="ghost",
                      size=9, pady=4).pack(side="left")
        W.make_button(quick, "全不选", lambda: self._set_all(False), kind="ghost",
                      size=9, pady=4).pack(side="left", padx=8)
        W.make_button(quick, "仅体测", lambda: self._set_kind("sport"), kind="ghost",
                      size=9, pady=4).pack(side="left")
        W.make_button(quick, "仅日常考核", lambda: self._set_kind("daily"), kind="ghost",
                      size=9, pady=4).pack(side="left", padx=8)
        W.make_button(quick, "仅专项技能", lambda: self._set_kind("skill"), kind="ghost",
                      size=9, pady=4).pack(side="left")

        W.label(inner, "判定规则：该生该时期/该学期有记录且成绩不为空即视为完整；"
                       "成绩填 0 也算已存在。",
                size=9, color=C["text_mute"], wraplength=560,
                justify="left").pack(anchor="w", pady=(10, 0))

        foot = tk.Frame(wrap, bg=C["bg"])
        foot.pack(fill="x", pady=(12, 0))
        W.make_button(foot, "导出 Excel", self._export, kind="primary", size=10,
                      pady=7).pack(side="right")
        W.make_button(foot, "取消", self.destroy, kind="secondary", size=10,
                      pady=7).pack(side="right", padx=10)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + max((pw.winfo_height() - self.winfo_height()) // 4, 20)
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    # ---------- 交互 ----------
    def _choose_roster(self):
        path = filedialog.askopenfilename(
            parent=self, title="选择学生名单（用于匹配核查）",
            filetypes=[("Excel 文件", "*.xlsx *.xlsm"), ("CSV 文件", "*.csv"),
                       ("所有文件", "*.*")])
        if not path:
            return
        self.roster_path = path
        self.roster_label.configure(text=os.path.basename(path), fg=C["text"])

    def _set_all(self, value):
        for var in self.vars.values():
            var.set(value)

    def _set_kind(self, kind):
        for item in config.ARCHIVE_ITEMS:
            if item["key"] in self.vars:
                self.vars[item["key"]].set(item["kind"] == kind)

    def _selected_items(self):
        return [it for it in config.ARCHIVE_ITEMS if self.vars[it["key"]].get()]

    def _export(self):
        items = self._selected_items()
        if not items:
            messagebox.showwarning("还没勾选", "请至少勾选一项要检查的成绩。", parent=self)
            return
        school = self.school_var.get()
        grade = self.grade_var.get()
        school = "" if school in ("", "全部学校") else school
        grade = "" if grade in ("", "全部年级") else grade

        path = filedialog.asksaveasfilename(
            parent=self, title="保存缺失成绩名单", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="缺失成绩名单_%s.xlsx" % helpers.timestamp(),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return

        scope = "%s / %s" % (school or "全部学校", grade or "全部年级")
        if self.roster_path:
            scope = "按上传名单：%s" % os.path.basename(self.roster_path)
        item_text = "、".join("%s%s" % (it["type"], it["label"]) for it in items)
        roster_path = self.roster_path

        def work(cb):
            test_nos = None
            roster_errors = None
            roster_note = ""
            if roster_path:
                if cb:
                    cb(1, 4, "正在核对上传名单…")
                rr = importer.validate_roster(roster_path)
                roster_errors = rr["errors"]
                test_nos = [x["test_no"] for x in rr["matched"]]
                roster_note = "名单 %d 人，匹配 %d 人，异常 %d 条" % (
                    rr["total"], len(rr["matched"]), len(roster_errors))
            if cb:
                cb(2, 4, "正在统计已有成绩…")
            gaps, stats = db.find_archive_gaps(school="" if test_nos is not None else school,
                                               grade="" if test_nos is not None else grade,
                                               items=items, test_nos=test_nos)
            stats["roster_note"] = roster_note
            if cb:
                cb(3, 4, "正在生成 Excel…")
            out = exporter.export_archive_gaps(path, gaps, stats, scope_text=scope,
                                              item_text=item_text,
                                              roster_errors=roster_errors)
            return (out, stats)

        def done(result):
            out, stats = result
            self.destroy()
            note = ("\n" + stats["roster_note"]) if stats.get("roster_note") else ""
            if not stats["missing_students"]:
                messagebox.showinfo(
                    "导出完成",
                    "核查 %d 名学生，勾选的 %d 项成绩全部完整，名单为空白表。%s\n\n%s"
                    % (stats["students"], stats["checked"], note, out), parent=self.page)
            else:
                messagebox.showinfo(
                    "导出完成",
                    "核查 %d 名学生，其中 %d 名存在缺失。%s\n\n已保存：%s"
                    % (stats["students"], stats["missing_students"], note, out),
                    parent=self.page)
            if W.confirm(self.page, "导出完成", "名单已保存到：\n%s\n\n是否立即打开？" % out):
                helpers.open_in_explorer(out)

        W.run_with_progress(self, "正在导出缺失名单", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("导出失败", str(e),
                                                                    parent=self),
                            message="正在统计…")
