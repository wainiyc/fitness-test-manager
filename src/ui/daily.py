# -*- coding: utf-8 -*-
"""
ui/daily.py —— 日常参与情况考核成绩（V1.5.0 新增）
------------------------------------------------------------------
* 导入：按身份证号匹配学生，校验姓名；导入时选择成绩上传时间（年月）
* 自动标注：年级（初一/初二/初三）+ 学期（上/下），由「年级 + 成绩上传时间」现算
  规则：3~8 月为下学期，9~12 月及次年 1~2 月为上学期
* 列表筛选、导出、删除（删除需密码）
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox

import config
import db
from ui import widgets as W
from ui.students import ImportResultDialog
from utils import exporter, helpers, importer

C = config.COLORS
F = config.font


class DailyPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.file_path = ""
        self._cache = {}
        self._raw = []
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "日常参与情况考核",
                        "按身份证号匹配导入，系统自动标注所属年级与学期",
                        bg=C["bg"]).pack(fill="x")

        # 导入区
        imp = W.Card(wrap, padding=14)
        imp.pack(fill="x", pady=(14, 8))
        row = tk.Frame(imp.body, bg=C["card"])
        row.pack(fill="x")

        W.label(row, "成绩上传时间", size=10, color=C["text_sub"]).pack(side="left")
        self.date_picker = W.ExamDatePicker(row, bg=C["card"])
        self.date_picker.pack(side="left", padx=(8, 16))

        W.make_button(row, "选择 Excel", self._choose_file, kind="ghost", size=10,
                      pady=6).pack(side="left")
        self.file_var = tk.StringVar(value="尚未选择文件")
        W.label(row, textvariable=self.file_var, size=9, color=C["text_sub"]).pack(
            side="left", padx=10)
        W.make_button(row, "开始导入", self._start_import, kind="primary", size=10,
                      pady=6).pack(side="right")
        W.make_button(row, "下载模板", self._download_template, kind="ghost", size=10,
                      pady=6).pack(side="right", padx=8)

        # 筛选区
        bar = W.Card(wrap, padding=14)
        bar.pack(fill="x", pady=(0, 10))
        row2 = tk.Frame(bar.body, bg=C["card"])
        row2.pack(fill="x")

        W.label(row2, "关键词", size=10, color=C["text_sub"]).pack(side="left")
        self.kw_var = tk.StringVar()
        e = W.make_entry(row2, self.kw_var, width=15)
        e.pack(side="left", padx=(8, 12), ipady=6)
        e.bind("<Return>", lambda ev: self.refresh())

        W.label(row2, "成绩上传时间", size=10, color=C["text_sub"]).pack(side="left")
        self.exam_var = tk.StringVar(value="全部考试")
        self.exam_combo = W.make_combo(row2, ["全部考试"], self.exam_var, width=13)
        self.exam_combo.pack(side="left", padx=(6, 12))
        self.exam_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.label(row2, "年级", size=10, color=C["text_sub"]).pack(side="left")
        self.stage_var = tk.StringVar(value="全部年级")
        self.stage_combo = W.make_combo(row2, ["全部年级"] + config.GRADE_ORDER,
                                        self.stage_var, width=9)
        self.stage_combo.pack(side="left", padx=(6, 12))
        self.stage_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.label(row2, "学校", size=10, color=C["text_sub"]).pack(side="left")
        self.school_var = tk.StringVar(value="全部学校")
        self.school_combo = W.make_combo(row2, ["全部学校"], self.school_var, width=14)
        self.school_combo.pack(side="left", padx=(6, 12))
        self.school_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.make_button(row2, "查询", self.refresh, kind="secondary", size=10,
                      pady=6).pack(side="left")
        W.make_button(row2, "重置", self._reset, kind="ghost", size=10,
                      pady=6).pack(side="left", padx=6)

        row3 = tk.Frame(bar.body, bg=C["card"])
        row3.pack(fill="x", pady=(10, 0))
        W.label(row3, "标注规则：9 月为新学年起点（2025级：2025年9月—2026年8月为初一，"
                      "2026年9月起为初二）；3~8月为下学期，9~2月为上学期",
                size=9, color=C["text_mute"], bg=C["card"]).pack(side="left")
        W.make_button(row3, "导出成绩表", self._export, kind="ghost", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row3, "删除记录", self._delete_selected, kind="secondary", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row3, "删除本次全部", self._delete_whole_exam, kind="secondary",
                      size=10, pady=6).pack(side="right", padx=4)

        cols = [
            ("name", "姓名", 80, "center"),
            ("grade", "年级", 75, "center"),
            ("stage_sem", "年级学期", 115, "center"),
            ("cls", "班级", 120, "w"),
            ("school", "学校", 135, "w"),
            ("date", "成绩上传时间", 110, "center"),
            ("score", "日常考核成绩", 105, "center"),
            ("remark", "备注", 140, "w"),
        ]
        self.table = W.DataTable(wrap, cols, height=14, on_double=self._open_edit)
        self.table.pack(fill="both", expand=True)

        self.count_label = W.label(wrap, "", size=9, color=C["text_mute"], bg=C["bg"])
        self.count_label.pack(anchor="w", pady=(8, 0))

    # ---------- 导入 ----------
    def _choose_file(self):
        path = filedialog.askopenfilename(
            title="选择日常考核成绩 Excel", parent=self,
            filetypes=[("Excel 文件", "*.xlsx *.xlsm"), ("CSV 文件", "*.csv"),
                       ("所有文件", "*.*")])
        if not path:
            return
        self.file_path = path
        self.file_var.set(os.path.basename(path))

    def _download_template(self):
        try:
            path = helpers.unique_path(config.TEMPLATE_DIR, "日常考核成绩导入模板.xlsx")
            exporter.write_import_template("daily", path)
        except Exception as exc:
            messagebox.showerror("生成模板失败", str(exc), parent=self)
            return
        W.toast(self, "模板已生成")
        helpers.open_in_explorer(path)

    def _start_import(self):
        exam_date = self.date_picker.get()
        if not helpers.is_valid_exam_date(exam_date):
            messagebox.showwarning("请选择成绩上传时间", "请选择上传时间的年和月。", parent=self)
            return
        if not self.file_path:
            messagebox.showwarning("还没选文件", "请先选择日常考核成绩 Excel。", parent=self)
            return

        def work(cb):
            return importer.validate_daily(self.file_path, exam_date, cb)

        W.run_with_progress(self, "正在校验日常考核成绩", work,
                            on_done=lambda r: self._handle_result(r, exam_date),
                            on_error=lambda e: messagebox.showerror("导入失败", str(e),
                                                                    parent=self),
                            message="正在读取并校验数据…")

    def _handle_result(self, result, exam_date):
        valid, conflicts, errors = result["valid"], result["conflicts"], result["errors"]
        differ = result.get("differ") or []
        self.app.last_import_errors = errors
        label = helpers.format_exam_date(exam_date)
        semester = helpers.semester_of(exam_date)

        if not valid and not conflicts and not differ:
            dlg = ImportResultDialog(
                self, title="日常考核导入校验结果", total=result["total"], ok_count=0,
                errors=errors, extra="没有可导入的数据，请检查文件内容。",
                on_confirm=None, error_title="日常考核异常数据 %s" % label)
            dlg.show()
            if errors:
                W.auto_export_errors(self, errors, title="日常考核异常数据 %s" % label,
                                     default_name="日常考核异常_%s.xlsx" % helpers.timestamp())
            return

        overwrite = True
        if conflicts:
            idx = W.ask_three(
                self, "该考试已有日常考核成绩",
                "成绩上传时间 %s（%s）已有 %d 名学生的日常考核成绩。\n\n"
                "· 覆盖：用新数据替换旧成绩\n· 跳过：保留旧成绩，只导入新增学生"
                % (label, semester, len(conflicts)),
                ["覆盖已有成绩", "跳过已有记录", "取消"])
            if idx is None:
                return
            overwrite = (idx == 0)

        def do_commit():
            def work(cb):
                return importer.commit_daily(valid, conflicts, overwrite=overwrite,
                                             progress_cb=cb)

            def done(res):
                ins, upd, skip = res
                messagebox.showinfo(
                    "导入完成",
                    "成绩上传时间：%s（%s）\n\n新增：%d 条\n覆盖更新：%d 条\n跳过：%d 条\n"
                    "异常未导入：%d 行" % (label, semester, ins, upd, skip, len(errors)),
                    parent=self)
                self.refresh()
                self.app.refresh_home_later()

            W.run_with_progress(self, "正在写入日常考核成绩", work, on_done=done,
                                on_error=lambda e: messagebox.showerror("写入失败", str(e),
                                                                        parent=self))

        dlg = ImportResultDialog(
            self, title="日常考核导入校验结果", total=result["total"],
            ok_count=len(valid) + (len(conflicts) if overwrite else 0), errors=errors,
            extra="该上传时间标注：%s；已有记录 %d 条（%s）。" %
                  (semester, len(conflicts), "将覆盖" if overwrite else "将跳过"),
            on_confirm=do_commit if (valid or (conflicts and overwrite)) else None,
            error_title="日常考核异常数据 %s" % label,
            stats_extra=[("信息不一致", len(differ), C["warning"])] if differ else None,
            on_update=(lambda: self._apply_student_fix(differ, exam_date)) if differ
            else None,
            update_text="以文件为准更新学生信息",
            update_hint=("有 %d 名学生的学校/班级/姓名/性别/年级与系统不一致，已列入异常表；"
                         "如确认以本次文件为准，点上方按钮并输入二次密码，"
                         "更新后这些学生的成绩会一并导入。" % len(differ))
            if differ else "")
        dlg.show()
        if errors:
            W.auto_export_errors(self, errors, title="日常考核异常数据 %s" % label,
                                 default_name="日常考核异常_%s.xlsx" % helpers.timestamp())

    def _apply_student_fix(self, differ, exam_date):
        """以文件为准更新学生信息（需密码），随后导入这些学生的成绩"""
        if not differ:
            return
        if not W.ask_op(self, "更新学生信息需要二次密码",
                                    "将按文件更新 %d 名学生的信息，请输入二次密码：" % len(differ)):
            return

        rows = [{"student_id": d["student_id"], "data": dict(d["data"])} for d in differ]
        recs = importer.daily_records_from_diffs(differ, exam_date)

        def work(cb):
            cb(1, 3, "正在更新学生信息…")
            res = importer.apply_student_updates(rows)
            cb(2, 3, "正在写入日常考核成绩…")
            ins, upd, skip = importer.commit_daily(recs, [], overwrite=False)
            cb(3, 3, "完成")
            return res, (ins, upd, skip)

        def done(payload):
            res, (ins, upd, skip) = payload
            msg = "已更新 %d 名学生" % res["updated"]
            if res["force_cleared"]:
                msg += "\n清除强行注册标记：%d 人" % res["force_cleared"]
            if res["skipped"]:
                msg += "\n跳过 %d 条：\n" % len(res["skipped"]) + "\n".join(
                    "· %s：%s" % item for item in res["skipped"][:10])
            msg += "\n\n日常考核成绩：新增 %d 条，跳过 %d 条（该上传时间已有记录）" % (
                ins, skip)
            messagebox.showinfo("更新完成", msg, parent=self)
            self.refresh()
            self.app.refresh_home_later()

        W.run_with_progress(self, "正在更新学生信息", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("更新失败", str(e),
                                                                    parent=self))

    # ---------- 列表 ----------
    def _reset(self):
        self.kw_var.set("")
        self.exam_var.set("全部考试")
        self.stage_var.set("全部年级")
        self.school_var.set("全部学校")
        self.refresh()

    def refresh(self):
        if not self.winfo_exists():
            return
        dates = ["全部考试"] + [helpers.format_exam_date(d) for d in db.list_daily_dates()]
        self._date_map = {"全部考试": ""}
        for d in db.list_daily_dates():
            self._date_map[helpers.format_exam_date(d)] = d
        self.exam_combo.configure(values=dates)
        schools = ["全部学校"] + db.distinct_values("school")
        self.school_combo.configure(values=schools)
        if self.exam_var.get() not in dates:
            self.exam_var.set("全部考试")
        if self.school_var.get() not in schools:
            self.school_var.set("全部学校")

        exam_date = self._date_map.get(self.exam_var.get(), "")
        school = "" if self.school_var.get() == "全部学校" else self.school_var.get()
        stage = "" if self.stage_var.get() == "全部年级" else self.stage_var.get()
        rows = db.fetch_daily(school=school, exam_date=exam_date, stage=stage,
                              keyword=self.kw_var.get().strip())
        self._raw = rows
        self._cache = {}
        data = []
        for r in rows[:1500]:
            iid = str(r["id"])
            self._cache[iid] = r
            data.append((iid, [
                r["name"] or "—", helpers.grade_display(r.get("grade")),
                r.get("stage_sem") or "—",
                r["class_name"] or "—", r["school"] or "—",
                helpers.record_label(r), r.get("score") or "",
                r.get("remark") or "",
            ]))
        self.table.set_rows(data, empty_text="还没有日常考核成绩，先在上方导入")
        self.count_label.configure(text="共 %d 条日常考核记录" % len(rows))

    def _export(self):
        school = "" if self.school_var.get() == "全部学校" else self.school_var.get()
        exam_date = self._date_map.get(self.exam_var.get(), "")
        stage = "" if self.stage_var.get() == "全部年级" else self.stage_var.get()
        path = filedialog.asksaveasfilename(
            parent=self, title="导出日常考核成绩表", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="日常考核成绩_%s.xlsx" % helpers.timestamp(),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        keyword = self.kw_var.get().strip()

        def work(cb):
            cb(1, 2, "正在生成 Excel…")
            out = exporter.export_daily(path, school=school, exam_date=exam_date,
                                        stage=stage, keyword=keyword)
            cb(2, 2, "完成")
            return out

        def done(out):
            W.toast(self, "已导出日常考核成绩表")
            if W.confirm(self, "导出完成", "文件已保存到：\n%s\n\n是否立即打开？" % out):
                helpers.open_in_explorer(out)

        W.run_with_progress(self, "正在导出日常考核成绩", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("导出失败", str(e),
                                                                    parent=self),
                            message="正在生成 Excel，请稍候…")

    def _delete_whole_exam(self):
        """删除某个成绩上传时间的全部日常考核成绩（按上方筛选的时间）"""
        exam_label = self.exam_var.get()
        exam_date = self._date_map.get(exam_label, "")
        if not exam_date:
            messagebox.showwarning(
                "请先选择成绩上传时间",
                "「删除本次全部」需要先在筛选区选定一个成绩上传时间（不能是“全部考试”）。",
                parent=self)
            return
        label = helpers.format_exam_date(exam_date)
        total = db.count_daily_by_exam_date(exam_date)
        if not total:
            messagebox.showinfo("没有记录", "%s 已经没有日常考核成绩了。" % label, parent=self)
            return
        if not W.double_confirm(
                self, "删除本次全部日常考核成绩",
                "将删除成绩上传时间【%s】的全部 %d 条日常考核成绩。\n"
                "删除后无法恢复，建议先在【系统设置】里备份数据库。" % (label, total),
                word="删除本次全部成绩"):
            return
        if not W.ask_op(self, "删除需要二次密码",
                                    "请输入二次密码以确认删除 %s 的 %d 条成绩："
                                    % (label, total)):
            return
        deleted = db.delete_daily_by_exam_date(exam_date)
        W.toast(self, "已删除 %s 的 %d 条日常考核成绩" % (label, deleted))
        self.refresh()
        self.app.refresh_home_later()

    def _open_edit(self, iid):
        rec = self._cache.get(iid)
        if not rec:
            return
        DailyEditDialog(self, rec, on_saved=self.refresh)

    def _delete_selected(self):
        iid = self.table.selected_iid()
        if not iid:
            messagebox.showinfo("提示", "请先选中一条记录。", parent=self)
            return
        rec = self._cache.get(iid)
        if not rec:
            return
        if not W.ask_op(self, "删除日常考核成绩", "请输入二次密码以确认删除："):
            return
        if not W.double_confirm(self, "删除记录",
                                "确定删除【%s %s】的日常考核记录吗？"
                                % (rec["name"], helpers.format_exam_date(rec["exam_date"])),
                                word="删除该条记录"):
            return
        try:
            db.delete_daily(rec["id"])
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc), parent=self)
            return
        W.toast(self, "已删除")
        self.refresh()
        self.app.refresh_home_later()


class DailyEditDialog(tk.Toplevel):
    """修改日常考核成绩 / 备注（需二次密码）"""

    def __init__(self, parent, record, on_saved=None):
        super().__init__(parent)
        self.parent_page = parent
        self.record = record
        self.on_saved = on_saved
        self.title("修改日常考核成绩 - %s" % (record.get("name") or ""))
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        W.label(body, "%s  %s" % (record.get("test_no") or "", record.get("name") or ""),
                size=13, bold=True, bg=C["card"]).pack(anchor="w")
        W.label(body, "%s · %s · %s · 上传时间 %s" % (
            record.get("school") or "—", record.get("class_name") or "—",
            record.get("stage_sem") or "—",
            helpers.format_exam_date(record.get("exam_date"))),
            size=9, color=C["text_mute"], bg=C["card"]).pack(anchor="w", pady=(4, 14))

        self.score_var = tk.StringVar(value=record.get("score") or "")
        self.remark_var = tk.StringVar(value=record.get("remark") or "")
        for label, var in (("日常考核成绩", self.score_var), ("备注", self.remark_var)):
            r = tk.Frame(body, bg=C["card"])
            r.pack(fill="x", pady=6)
            tk.Label(r, text=label, font=F(10), bg=C["card"], fg=C["text_sub"],
                     width=12, anchor="w").pack(side="left")
            W.make_entry(r, var, width=24).pack(side="left", ipady=6)

        self.tip = W.label(body, "", size=9, color=C["danger"], bg=C["card"])
        self.tip.pack(anchor="w", pady=(8, 0))

        btns = tk.Frame(body, bg=C["card"])
        btns.pack(fill="x", pady=(14, 0))
        W.make_button(btns, "保存修改", self._save, kind="primary").pack(side="right")
        W.make_button(btns, "取消", self.destroy, kind="secondary").pack(side="right",
                                                                         padx=8)

    def _save(self):
        score = self.score_var.get().strip()
        if not score:
            self.tip.configure(text="请填写日常考核成绩（免考请填 0 或按政策填分）")
            return
        if not W.ask_op(self, "修改需要二次密码", "请输入二次密码以保存修改："):
            return
        db.update_daily(self.record["id"], {"score": score,
                                            "remark": self.remark_var.get().strip()})
        W.toast(self.parent_page, "已保存修改")
        if self.on_saved:
            self.on_saved()
        self.destroy()
