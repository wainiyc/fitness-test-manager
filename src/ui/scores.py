# -*- coding: utf-8 -*-
"""
ui/scores.py —— 成绩导入 / 成绩维护（V1.5.0）
------------------------------------------------------------------
* 成绩导入：按【考试日期（年月）】导入，全部列原样保存；
  测试号或身份证号匹配，并校验姓名一致性（不一致计入异常数据）；
  该考试日期已有成绩时弹窗选 覆盖 / 跳过；异常数据自动导出。
* 成绩维护：可按关键词/考试日期/学校/年级/免考/等级筛选，点表头可排序；
  双击查看成绩（只读），修改需输入二次密码。
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import config
import db
from ui import widgets as W
from ui.students import ImportResultDialog
from utils import exporter, helpers, importer

C = config.COLORS
F = config.font


# ==================== 成绩导入 ====================
class ScoresImportPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.file_path = ""
        self._build()
        self.refresh()

    def _build(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "体测成绩导入",
                        "按考试日期（年月）批量导入体测成绩，全部原始列完整保存",
                        bg=C["bg"]).pack(fill="x")

        cols = tk.Frame(wrap, bg=C["bg"])
        cols.pack(fill="both", expand=True, pady=(14, 0))
        cols.columnconfigure(0, weight=3, uniform="c")
        cols.columnconfigure(1, weight=2, uniform="c")
        cols.rowconfigure(0, weight=1)

        left = W.Card(cols, padding=22)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        body = left.body
        W.label(body, "导入设置", size=13, bold=True).pack(anchor="w")
        W.label(body, "一次导入对应一次考试，系统据此标注体测时期（初一/初二/初三时期）。",
                size=9, color=C["text_mute"]).pack(anchor="w", pady=(4, 16))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        tk.Label(row, text="考试日期", font=F(10), bg=C["card"], fg=C["text_sub"],
                 width=8, anchor="w").pack(side="left")
        self.date_picker = W.ExamDatePicker(row, bg=C["card"])
        self.date_picker.pack(side="left")
        W.label(row, "如 2026年10月", size=9, color=C["text_mute"]).pack(side="left", padx=10)

        file_row = tk.Frame(body, bg=C["card"])
        file_row.pack(fill="x", pady=(16, 0))
        tk.Label(file_row, text="成绩文件", font=F(10), bg=C["card"], fg=C["text_sub"],
                 width=8, anchor="w").pack(side="left", anchor="n")
        fbox = tk.Frame(file_row, bg=C["card"])
        fbox.pack(side="left", fill="x", expand=True)
        self.file_var = tk.StringVar(value="尚未选择文件")
        tk.Label(fbox, textvariable=self.file_var, font=F(9), bg="#F7F9FD", fg=C["text_sub"],
                 anchor="w", padx=12, pady=10, wraplength=330, justify="left",
                 highlightthickness=1, highlightbackground=C["border"]).pack(fill="x")
        browse = tk.Frame(fbox, bg=C["card"])
        browse.pack(fill="x", pady=(10, 0))
        W.make_button(browse, "选择 Excel 文件", self._choose_file, kind="ghost", size=10,
                      pady=6).pack(side="left")
        W.make_button(browse, "下载导入模板", self._download_template, kind="ghost",
                      size=10, pady=6).pack(side="left", padx=8)

        W.make_button(body, "开始导入", self._start_import, kind="primary", size=11,
                      pady=10).pack(fill="x", pady=(20, 0))

        tips = [
            "  导入规则说明",
            "  · 成绩表需有【测试号】或【身份证号】列，系统按此匹配学生",
            "  · 匹配后校验姓名是否一致，不一致的行会作为异常数据导出",
            "  · 该考试日期已有成绩时，弹窗让你选择“覆盖”或“跳过”",
            "  · 异常行写入异常数据表（含异常原因备注），不影响其他行导入",
            "  · 按考试日期自动标注体测时期：初一时期 / 初二时期 / 初三时期",
        ]
        tip_box = tk.Frame(body, bg="#F7F9FD", highlightthickness=1,
                           highlightbackground=C["border"])
        tip_box.pack(fill="x", pady=(20, 0))
        for i, t in enumerate(tips):
            tk.Label(tip_box, text=t, font=F(9, i == 0), bg="#F7F9FD",
                     fg=C["text_sub"] if i else C["text"], anchor="w", justify="left",
                     wraplength=430).pack(fill="x", padx=12, pady=(10 if i == 0 else 2))

        right = W.Card(cols, padding=18)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        head_row = tk.Frame(right.body, bg=C["card"])
        head_row.pack(fill="x")
        W.label(head_row, "已导入考试概览", size=13, bold=True).pack(side="left")
        W.make_button(head_row, "删除该次考试成绩", self._delete_exam,
                      kind="secondary", size=9, pady=4).pack(side="right")
        W.label(right.body, "双击某次考试可查看明细；选中一行后可整场删除", size=9,
                color=C["text_mute"]).pack(anchor="w", pady=(4, 12))
        self.exam_table = W.DataTable(right.body, [
            ("date", "考试日期", 90, "center"),
            ("stage", "涉及时期", 128, "center"),
            ("count", "条数", 60, "center"),
        ], height=10, on_double=self._open_exam_detail)
        self.exam_table.pack(fill="both", expand=True)

    # ---------- 交互 ----------
    def _choose_file(self):
        path = filedialog.askopenfilename(
            title="选择成绩 Excel", parent=self,
            filetypes=[("Excel 文件", "*.xlsx *.xlsm"), ("CSV 文件", "*.csv"),
                       ("所有文件", "*.*")])
        if not path:
            return
        self.file_path = path
        self.file_var.set(os.path.basename(path) + "\n" + path)

    def _download_template(self):
        try:
            path = helpers.unique_path(config.TEMPLATE_DIR, "成绩导入模板.xlsx")
            exporter.write_import_template("score", path)
        except Exception as exc:
            messagebox.showerror("生成模板失败", str(exc), parent=self)
            return
        W.toast(self, "模板已生成")
        helpers.open_in_explorer(path)

    def _start_import(self):
        exam_date = self.date_picker.get()
        if not helpers.is_valid_exam_date(exam_date):
            messagebox.showwarning("请选择考试日期", "请选择考试的年和月。", parent=self)
            return
        if not self.file_path:
            messagebox.showwarning("还没选文件", "请先选择要导入的成绩 Excel 文件。", parent=self)
            return
        if db.count_students() == 0:
            messagebox.showwarning("学生库为空",
                                   "请先在【学生管理】中导入学生名单，再导入成绩。", parent=self)
            return

        def work(cb):
            return importer.validate_scores(self.file_path, exam_date, cb)

        W.run_with_progress(self, "正在校验成绩表", work,
                            on_done=lambda r: self._handle_result(r, exam_date),
                            on_error=lambda e: messagebox.showerror("导入失败", str(e),
                                                                    parent=self),
                            message="正在读取并校验成绩数据…")

    def _handle_result(self, result, exam_date):
        valid, conflicts, errors = result["valid"], result["conflicts"], result["errors"]
        self.app.last_import_errors = errors
        label = helpers.format_exam_date(exam_date)

        if not valid and not conflicts:
            dlg = ImportResultDialog(
                self, title="成绩导入校验结果", total=result["total"], ok_count=0,
                errors=errors, extra="没有可导入的数据，请检查文件内容。",
                on_confirm=None, error_title="成绩导入异常数据 %s" % label)
            dlg.show()
            if errors:
                W.auto_export_errors(self, errors, title="成绩导入异常数据 %s" % label,
                                     default_name="成绩导入异常_%s.xlsx" % helpers.timestamp())
            return

        overwrite = True
        if conflicts:
            idx = W.ask_three(
                self, "该考试已有成绩",
                "考试日期 %s 中已有 %d 名学生的成绩记录。\n\n"
                "· 覆盖：用新文件数据替换旧成绩（适用于补录/更正）\n"
                "· 跳过：保留旧成绩，只导入新增学生\n" % (label, len(conflicts)),
                ["覆盖已有成绩", "跳过已有记录", "取消"])
            if idx is None:
                return
            overwrite = (idx == 0)

        def do_commit():
            def work(cb):
                return importer.commit_scores(valid, conflicts, overwrite=overwrite,
                                              exam_date=exam_date, progress_cb=cb)

            def done(res):
                ins, upd, skip = res
                self._show_summary(ins, upd, skip, len(errors), exam_date)
                self.refresh()
                self.app.refresh_home_later()

            W.run_with_progress(self, "正在写入成绩", work, on_done=done,
                                on_error=lambda e: messagebox.showerror("写入失败", str(e),
                                                                        parent=self))

        dlg = ImportResultDialog(
            self, title="成绩导入校验结果", total=result["total"],
            ok_count=len(valid) + (len(conflicts) if overwrite else 0), errors=errors,
            extra="识别到 %d 个成绩列；该考试已有成绩 %d 条（%s）；考试日期 %s。" %
                  (len(result["matched_fields"]), len(conflicts),
                   "将覆盖" if overwrite else "将跳过", label),
            on_confirm=do_commit if (valid or (conflicts and overwrite)) else None,
            error_title="成绩导入异常数据 %s" % label)
        dlg.show()
        if errors:
            W.auto_export_errors(self, errors, title="成绩导入异常数据 %s" % label,
                                 default_name="成绩导入异常_%s.xlsx" % helpers.timestamp())

    def _show_summary(self, ins, upd, skip, errors, exam_date):
        lines = ["考试日期：%s" % helpers.format_exam_date(exam_date), "",
                 "新增成绩：%d 条" % ins, "覆盖更新：%d 条" % upd,
                 "跳过记录：%d 条" % skip, "异常未导入：%d 行" % errors]
        messagebox.showinfo("导入完成", "\n".join(lines), parent=self)
        W.toast(self, "导入完成：新增 %d / 更新 %d" % (ins, upd))

    def refresh(self):
        if not self.winfo_exists():
            return
        data = []
        with db.get_conn() as conn:
            rows = conn.execute(
                "SELECT s.exam_date d, COUNT(*) c, COUNT(DISTINCT st.school) sc,"
                " SUM(IFNULL(s.manual,0)) mc,"
                " GROUP_CONCAT(DISTINCT st.grade) grades"
                " FROM scores s LEFT JOIN students st ON st.test_no=s.test_no"
                " GROUP BY s.exam_date ORDER BY s.exam_date DESC").fetchall()
        for r in rows:
            stages = set()
            for grade in (r["grades"] or "").split(","):
                stage = helpers.stage_of(grade, r["d"])
                if stage:
                    stages.add(stage)
            ordered = sorted(stages, key=config.GRADE_ORDER.index)
            if len(ordered) >= 3:
                stage_text = "初一~初三时期"
            elif ordered:
                stage_text = "、".join(helpers.period_label(x) for x in ordered)
            else:
                stage_text = "—"
            count_text = "%d" % r["c"]
            if (r["mc"] or 0) > 0:
                count_text += "（手动 %d）" % r["mc"]
            data.append((r["d"], [helpers.format_exam_date(r["d"]), stage_text,
                                 count_text]))
        self.exam_table.set_rows(data, empty_text="还没有导入任何成绩")

    def _delete_exam(self):
        """删除整场（某考试日期）的体测成绩"""
        sel = self.exam_table.tree.selection()
        if not sel:
            messagebox.showwarning("还没选中考试", "请先在上面的概览表里选中一行考试日期。",
                                   parent=self)
            return
        exam_date = sel[0]
        label = helpers.format_exam_date(exam_date)
        total = db.count_scores_by_exam_date(exam_date)
        if not total:
            messagebox.showinfo("没有记录", "%s 已经没有成绩记录了。" % label, parent=self)
            return
        manual = db.count_manual_by_exam_date(exam_date)
        extra = "，其中 %d 条为手动记录" % manual if manual else ""
        if not W.double_confirm(
                self, "删除整场考试成绩",
                "将删除【%s】的全部 %d 条体测成绩%s（含免考与备注）。\n"
                "删除后无法恢复，建议先在【系统设置】里备份数据库。"
                % (label, total, extra),
                word="删除整场成绩"):
            return
        if not W.ask_op(self, "删除整场成绩需要二次密码",
                                    "请输入二次密码以确认删除 %s 的 %d 条成绩："
                                    % (label, total)):
            return
        deleted = db.delete_scores_by_exam_date(exam_date)
        W.toast(self, "已删除 %s 的 %d 条成绩" % (label, deleted))
        self.refresh()
        self.app.refresh_home_later()

    def _open_exam_detail(self, exam_date):
        records = db.fetch_scores_joined(exam_date=exam_date)
        if not records:
            return
        ExamDetailDialog(self, exam_date, records)


class ExamDetailDialog(tk.Toplevel):
    """某次考试的成绩明细预览（只读，可导出）"""

    def __init__(self, parent, exam_date, records):
        super().__init__(parent)
        self.parent_page = parent
        self.exam_date = exam_date
        self.records = records
        self.title("考试 %s 成绩明细" % helpers.format_exam_date(exam_date))
        self.configure(bg=C["card"])
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.geometry("1100x620")

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=18, pady=16)
        head = tk.Frame(body, bg=C["card"])
        head.pack(fill="x", pady=(0, 10))
        W.label(head, "考试 %s 成绩明细" % helpers.format_exam_date(exam_date),
                size=14, bold=True).pack(side="left")
        W.label(head, "共 %d 条" % len(records), size=9,
                color=C["text_mute"]).pack(side="left", padx=10)
        W.make_button(head, "导出明细表", self._export, kind="ghost", size=9,
                      pady=5).pack(side="right")

        cols = [("no", "测试号", 100, "center"), ("name", "姓名", 80, "center"),
                ("stage", "时期", 85, "center"), ("cls", "班级", 105, "w"),
                ("school", "学校", 140, "w"), ("exempt", "免考", 80, "center"),
                ("total", "总得分", 70, "center"), ("level", "等级", 70, "center"),
                ("bmi", "身高体重", 75, "center"), ("vc", "肺活量", 75, "center"),
                ("sit", "坐位体前屈", 90, "center"), ("jump", "立定跳远", 85, "center"),
                ("run", "跑步", 75, "center")]
        table = W.DataTable(body, cols, height=18)
        table.pack(fill="both", expand=True)
        data = []
        for r in records:
            run = r["run_800m"] if (r["gender"] or "") == "女" else r["run_1000m"]
            data.append([r["test_no"], r["name"] or "", r.get("stage_period") or "—",
                         r["class_name"] or "", r["school"] or "", r["exempt"] or "",
                         r["total_score"] or "", r.get("level_band") or "",
                         r["bmi"] or "", r["vital_capacity"] or "", r["sit_reach"] or "",
                         r["standing_jump"] or "", run or ""])
        table.set_rows(data)

    def _export(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="导出成绩明细", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="成绩明细_%s.xlsx" % helpers.format_exam_date(self.exam_date),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        exam_date = self.exam_date

        def work(cb):
            cb(1, 2, "正在生成 Excel…")
            out = exporter.export_detail(path, exam_date=exam_date)
            cb(2, 2, "完成")
            return out

        def done(out):
            W.toast(self.parent_page, "已导出明细表")
            helpers.open_in_explorer(out)

        W.run_with_progress(self, "正在导出成绩明细", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("导出失败", str(e),
                                                                    parent=self),
                            message="正在生成 Excel，请稍候…")


# ==================== 成绩维护 ====================
class ScoresMaintainPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._cache = {}
        self._raw = []
        self._build()
        self.refresh()

    def _build(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "体测成绩维护",
                        "双击查看成绩；修改需输入二次密码确认",
                        bg=C["bg"]).pack(fill="x")

        bar = W.Card(wrap, padding=14)
        bar.pack(fill="x", pady=(14, 10))
        row = tk.Frame(bar.body, bg=C["card"])
        row.pack(fill="x")

        W.label(row, "关键词", size=10, color=C["text_sub"]).pack(side="left")
        self.kw_var = tk.StringVar()
        e = W.make_entry(row, self.kw_var, width=16)
        e.pack(side="left", padx=(8, 12), ipady=6)
        e.bind("<Return>", lambda ev: self.refresh())

        W.label(row, "考试日期", size=10, color=C["text_sub"]).pack(side="left")
        self.exam_var = tk.StringVar(value="全部考试")
        self.exam_combo = W.make_combo(row, ["全部考试"], self.exam_var, width=13)
        self.exam_combo.pack(side="left", padx=(6, 12))
        self.exam_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.label(row, "时期", size=10, color=C["text_sub"]).pack(side="left")
        self.stage_var = tk.StringVar(value="全部时期")
        self.stage_combo = W.make_combo(row, ["全部时期"] + config.GRADE_ORDER,
                                        self.stage_var, width=9)
        self.stage_combo.pack(side="left", padx=(6, 12))
        self.stage_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.label(row, "学校", size=10, color=C["text_sub"]).pack(side="left")
        self.school_var = tk.StringVar(value="全部学校")
        self.school_combo = W.make_combo(row, ["全部学校"], self.school_var, width=14)
        self.school_combo.pack(side="left", padx=(6, 12))
        self.school_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.make_button(row, "查询", self.refresh, kind="secondary", size=10,
                      pady=6).pack(side="left")
        W.make_button(row, "重置", self._reset, kind="ghost", size=10,
                      pady=6).pack(side="left", padx=6)

        row2 = tk.Frame(bar.body, bg=C["card"])
        row2.pack(fill="x", pady=(10, 0))
        W.label(row2, "免考", size=10, color=C["text_sub"]).pack(side="left")
        self.exempt_var = tk.StringVar(value="全部")
        self.exempt_combo = W.make_combo(
            row2, ["全部", "仅看免考", "休学/转学", "非免考"], self.exempt_var, width=11)
        self.exempt_combo.pack(side="left", padx=(6, 14))
        self.exempt_combo.bind("<<ComboboxSelected>>", lambda ev: self._apply_filters())

        W.label(row2, "等级", size=10, color=C["text_sub"]).pack(side="left")
        self.level_var = tk.StringVar(value="全部等级")
        self.level_combo = W.make_combo(row2, ["全部等级"] + config.RATE_LEVELS,
                                        self.level_var, width=10)
        self.level_combo.pack(side="left", padx=(6, 14))
        self.level_combo.bind("<<ComboboxSelected>>", lambda ev: self._apply_filters())

        W.label(row2, "提示：点表头可排序（如点“总得分”按分数排序）", size=9,
                color=C["text_mute"], bg=C["card"]).pack(side="left", padx=8)
        W.make_button(row2, "查看 / 修改", self._open_selected, kind="primary", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row2, "删除记录", self._delete_selected, kind="secondary", size=10,
                      pady=6).pack(side="right", padx=4)

        cols = [
            ("test_no", "测试号", 88, "center"),
            ("name", "姓名", 68, "center"),
            ("gender", "性别", 42, "center"),
            ("grade", "年级", 70, "center"),
            ("stage", "时期", 78, "center"),
            ("cls", "班级", 88, "w"),
            ("school", "学校", 100, "w"),
            ("date", "考试日期", 85, "center"),
            ("exempt", "免考", 72, "center"),
            ("total", "总得分", 60, "center"),
            ("level", "等级", 60, "center"),
        ]
        self.table = W.DataTable(wrap, cols, height=15,
                                 on_double=lambda iid: self._open(iid))
        self.table.pack(fill="both", expand=True)

        self.count_label = W.label(wrap, "", size=9, color=C["text_mute"], bg=C["bg"])
        self.count_label.pack(anchor="w", pady=(8, 0))

    def _reset(self):
        self.kw_var.set("")
        self.exam_var.set("全部考试")
        self.stage_var.set("全部时期")
        self.school_var.set("全部学校")
        self.exempt_var.set("全部")
        self.level_var.set("全部等级")
        self.refresh()

    def refresh(self):
        dates = ["全部考试"] + [helpers.format_exam_date(d) for d in db.list_exam_dates()]
        date_map = {"全部考试": ""}
        for d in db.list_exam_dates():
            date_map[helpers.format_exam_date(d)] = d
        self.exam_combo.configure(values=dates)
        schools = ["全部学校"] + db.distinct_values("school")
        self.school_combo.configure(values=schools)
        if self.exam_var.get() not in dates:
            self.exam_var.set("全部考试")
        if self.school_var.get() not in schools:
            self.school_var.set("全部学校")
        self._date_map = date_map

        exam_date = date_map.get(self.exam_var.get(), "")
        school = "" if self.school_var.get() == "全部学校" else self.school_var.get()
        stage = "" if self.stage_var.get() in ("全部时期", "全部年级") else self.stage_var.get()
        rows = db.fetch_scores_joined(school=school, exam_date=exam_date, stage=stage,
                                      keyword=self.kw_var.get().strip())
        self._raw = rows
        self._apply_filters()

    def _apply_filters(self):
        rows = list(self._raw)
        exempt_mode = self.exempt_var.get()
        if exempt_mode == "仅看免考":
            rows = [r for r in rows if helpers.clean_text(r.get("exempt"))
                    and not helpers.is_absent_exempt(r.get("exempt"))]
        elif exempt_mode == "休学/转学":
            rows = [r for r in rows if helpers.is_absent_exempt(r.get("exempt"))]
        elif exempt_mode == "非免考":
            rows = [r for r in rows if not helpers.clean_text(r.get("exempt"))]
        level = self.level_var.get()
        if level and level != "全部等级":
            rows = [r for r in rows if r.get("level_band") == level]

        self._cache = {}
        data = []
        for r in rows[:1500]:
            iid = str(r["id"])
            self._cache[iid] = r
            data.append((iid, [
                r["test_no"], r["name"] or "—", r["gender"] or "—",
                r.get("grade_display") or "—", r.get("stage_period") or "—",
                r["class_name"] or "—", r["school"] or "—",
                helpers.record_label(r),
                r.get("exempt") or "—",
                helpers.fmt_num(r["total_score"]) or "—",
                r.get("level_band") or "—",
            ]))
        self.table.set_rows(data, empty_text="没有符合条件的成绩记录")
        self.count_label.configure(
            text="共 %d 条成绩记录（最多显示 1500 条，可用筛选缩小范围）" % len(rows))

    def _selected(self):
        iid = self.table.selected_iid()
        if not iid:
            messagebox.showinfo("提示", "请先选中一条成绩记录。", parent=self)
            return None
        return self._cache.get(iid)

    def _open_selected(self):
        row = self._selected()
        if row:
            self._open(str(row["id"]))

    def _open(self, iid):
        row = self._cache.get(iid)
        if row:
            ScoreDetailDialog(self, row, on_saved=self._on_saved)

    def _on_saved(self):
        self.refresh()
        self.app.refresh_home_later()

    def _delete_selected(self):
        row = self._selected()
        if not row:
            return
        if not W.ask_op(self, "需要密码确认",
                                    "删除成绩需要验证二次密码："):
            return
        msg = ("确定删除【%s %s】在 %s 的成绩记录吗？\n\n删除后该生该次考试将显示为缺考。"
               % (row["test_no"], row["name"] or "", helpers.record_label(row)))
        if not W.double_confirm(self, "删除成绩记录", msg, word="删除该条成绩"):
            return
        try:
            db.delete_score(row["id"])
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc), parent=self)
            return
        W.toast(self, "已删除成绩记录")
        self._on_saved()


class ScoreDetailDialog(tk.Toplevel):
    """
    成绩详情：默认只读；点【修改成绩】需输入二次密码后才可编辑。
    字段一行一个，免考放在最后。
    """

    def __init__(self, parent, record, on_saved=None):
        super().__init__(parent)
        self.parent_page = parent
        self.record = record
        self.on_saved = on_saved
        self.editable = False
        self.title("成绩详情 - %s %s" % (record["test_no"], record["name"] or ""))
        self.configure(bg=C["card"])
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.geometry("640x680")
        self._build()

    def _build(self):
        head = tk.Frame(self, bg=C["card"])
        head.pack(fill="x", padx=22, pady=(16, 6))
        W.label(head, "%s  %s" % (self.record["test_no"], self.record["name"] or ""),
                size=14, bold=True).pack(anchor="w")
        info = "%s · %s · %s · 年级 %s · %s · %s" % (
            self.record["school"] or "—", "—", self.record["class_name"] or "—",
            self.record.get("grade_display") or "—",
            helpers.record_label(self.record),
            self.record.get("stage_period") or "—")
        W.label(head, info, size=9, color=C["text_mute"]).pack(anchor="w", pady=(3, 0))

        state_row = tk.Frame(self, bg=C["card"])
        state_row.pack(fill="x", padx=22, pady=(8, 0))
        self.state_label = W.label(state_row, "当前为只读模式，修改成绩需要二次密码确认",
                                   size=9, color=C["warning"], bg="#FFF7E6",
                                   padx=10, pady=4)
        self.state_label.pack(anchor="w")

        W.hline(self, pady=8)

        scroll = W.ScrollFrame(self, bg=C["card"])
        scroll.pack(fill="both", expand=True, padx=20, pady=4)
        grid = tk.Frame(scroll.inner, bg=C["card"])
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(1, weight=1)

        self.vars = {}
        self.entries = {}
        for i, (col, header) in enumerate(config.EDIT_FIELDS):
            tk.Label(grid, text=header, font=F(10), bg=C["card"], fg=C["text_sub"],
                     anchor="e", width=14).grid(row=i, column=0, sticky="e", pady=4,
                                                padx=(4, 8))
            var = tk.StringVar(value=self.record.get(col) or "")
            self.vars[col] = var
            if col == config.EXEMPT_FIELD:
                # 免考：可下拉选 免考/残疾免考/休学/转学，也可手工填其它说明
                entry = ttk.Combobox(grid, textvariable=var, font=F(10),
                                     values=config.EXEMPT_OPTIONS, state="disabled")
                entry.grid(row=i, column=1, sticky="ew", pady=4, padx=(0, 12), ipady=3)
            else:
                entry = tk.Entry(grid, textvariable=var, font=F(10), relief="flat", bd=0,
                                 highlightthickness=1, highlightbackground=C["border"],
                                 bg="#F7F9FD", fg=C["text"], state="readonly",
                                 readonlybackground="#F7F9FD", insertbackground=C["text"])
                entry.grid(row=i, column=1, sticky="ew", pady=4, padx=(0, 12), ipady=5)
            self.entries[col] = entry

        W.label(self, "提示：成绩按原样保存为文本，可填 8'30\" 这类分秒格式；留空表示该项无成绩。",
                size=9, color=C["text_mute"], bg=C["card"]).pack(anchor="w", padx=24,
                                                                 pady=(4, 0))

        btns = tk.Frame(self, bg=C["card"])
        btns.pack(fill="x", padx=22, pady=(10, 16))
        self.save_btn = W.make_button(btns, "保存修改", self._save, kind="secondary")
        self.save_btn.pack(side="right")
        self.save_btn.configure(state="disabled", bg="#EEF2F9", fg=C["text_mute"],
                                disabledforeground=C["text_mute"])
        W.make_button(btns, "关闭", self.destroy, kind="secondary").pack(side="right", padx=8)
        self.edit_btn = W.make_button(btns, "修改成绩（需密码）", self._unlock, kind="ghost")
        self.edit_btn.pack(side="left")
        self.delete_btn = W.make_button(btns, "删除本条", self._delete, kind="ghost")
        self.delete_btn.pack(side="left", padx=8)

    def _unlock(self):
        if not W.ask_op(self, "修改成绩需要二次密码", "请输入二次密码以解锁编辑："):
            return
        self.editable = True
        for col, entry in self.entries.items():
            if isinstance(entry, ttk.Combobox):
                entry.configure(state="normal")
            else:
                entry.configure(state="normal", bg=C["white"],
                                readonlybackground=C["white"])
        self.save_btn.configure(state="normal", bg=C["primary"], fg="white",
                                activebackground=C["primary_dark"])
        self.state_label.configure(text="已解锁：可修改下方成绩后点击【保存修改】",
                                   fg=C["success"], bg="#E9F9F0")
        self.edit_btn.configure(state="disabled")

    def _save(self):
        if not self.editable:
            return
        values = {k: v.get().strip() for k, v in self.vars.items()}
        try:
            db.update_score(self.record["id"], values)
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self)
            return
        W.toast(self.parent_page, "成绩已更新")
        if self.on_saved:
            self.on_saved()
        self.destroy()

    def _delete(self):
        if not W.ask_op(self, "删除成绩需要二次密码", "请输入二次密码以确认删除："):
            return
        if not W.double_confirm(self, "删除成绩记录", "确定删除这条成绩记录吗？",
                                word="删除该条成绩"):
            return
        try:
            db.delete_score(self.record["id"])
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc), parent=self)
            return
        W.toast(self.parent_page, "已删除")
        if self.on_saved:
            self.on_saved()
        self.destroy()
