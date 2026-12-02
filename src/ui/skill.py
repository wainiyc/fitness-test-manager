# -*- coding: utf-8 -*-
"""
ui/skill.py —— 专项技能体测（V4.1.0）
------------------------------------------------------------------
* 每个学生整个初中只有一条记录，考试时间在初三下学期
* Excel 批量导入（身份证号、姓名、年级、专项技能体测得分、免考）
* 列表可筛选，双击可改得分/免考（需二次密码）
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

COLUMNS = [
    ("name", "姓名", 90, "center"),
    ("grade", "年级", 80, "center"),
    ("cls", "班级", 110, "w"),
    ("school", "学校", 150, "w"),
    ("date", "考试时间", 100, "center"),
    ("score", config.SKILL_SCORE_LABEL, 150, "center"),
    ("exempt", "免考", 90, "center"),
]


class SkillPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.file_path = ""
        self._cache = {}
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "专项技能体测",
                        "每人一条记录，初三下学期考试；按身份证号匹配导入",
                        bg=C["bg"]).pack(fill="x")

        imp = W.Card(wrap, padding=14)
        imp.pack(fill="x", pady=(14, 8))
        row = tk.Frame(imp.body, bg=C["card"])
        row.pack(fill="x")
        W.label(row, "考试时间", size=10, color=C["text_sub"]).pack(side="left")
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

        # 筛选
        bar = W.Card(wrap, padding=14)
        bar.pack(fill="x", pady=(0, 10))
        row2 = tk.Frame(bar.body, bg=C["card"])
        row2.pack(fill="x")

        W.label(row2, "关键词", size=10, color=C["text_sub"]).pack(side="left")
        self.kw_var = tk.StringVar()
        e = W.make_entry(row2, self.kw_var, width=15)
        e.pack(side="left", padx=(8, 12), ipady=6)
        e.bind("<Return>", lambda ev: self.refresh())

        W.label(row2, "年级", size=10, color=C["text_sub"]).pack(side="left")
        self.grade_var = tk.StringVar(value="全部年级")
        self.grade_combo = W.make_combo(row2, ["全部年级"] + db.distinct_values("grade"),
                                        self.grade_var, width=10)
        self.grade_combo.pack(side="left", padx=(6, 12))
        self.grade_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.label(row2, "学校", size=10, color=C["text_sub"]).pack(side="left")
        self.school_var = tk.StringVar(value="全部学校")
        self.school_combo = W.make_combo(row2, ["全部学校"] + db.distinct_values("school"),
                                         self.school_var, width=14)
        self.school_combo.pack(side="left", padx=(6, 12))
        self.school_combo.bind("<<ComboboxSelected>>", lambda ev: self.refresh())

        W.make_button(row2, "查询", self.refresh, kind="secondary", size=10,
                      pady=6).pack(side="left")
        W.make_button(row2, "重置", self._reset, kind="ghost", size=10,
                      pady=6).pack(side="left", padx=6)

        row3 = tk.Frame(bar.body, bg=C["card"])
        row3.pack(fill="x", pady=(10, 0))
        W.label(row3, "双击某行可修改得分与免考；删除需要二次密码", size=9,
                color=C["text_mute"], bg=C["card"]).pack(side="left")
        W.make_button(row3, "导出成绩表", self._export, kind="ghost", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row3, "删除选中", self._delete_selected, kind="secondary",
                      size=10, pady=6).pack(side="right", padx=4)

        table_card = tk.Frame(wrap, bg=C["card"])
        table_card.pack(fill="both", expand=True)
        self.table = W.DataTable(table_card, COLUMNS, height=14,
                                 on_double=self._open_edit)
        self.table.pack(fill="both", expand=True)

        foot = tk.Frame(wrap, bg=C["bg"])
        foot.pack(fill="x", pady=(8, 0))
        self.count_label = W.label(foot, "", size=9, color=C["text_mute"], bg=C["bg"])
        self.count_label.pack(side="left")

    # ---------- 数据 ----------
    def refresh(self):
        if not self.winfo_exists():
            return
        school = "" if self.school_var.get() in ("", "全部学校") else self.school_var.get()
        grade = "" if self.grade_var.get() in ("", "全部年级") else self.grade_var.get()
        rows = db.fetch_skill(school=school, grade=grade,
                              keyword=self.kw_var.get().strip())
        self._cache = {}
        data = []
        for r in rows:
            iid = str(r["id"])
            self._cache[iid] = r
            data.append((iid, [
                r.get("name") or "—", r.get("grade_display") or "—",
                r.get("class_name") or "—", r.get("school") or "—",
                r.get("exam_label") or "—", r.get("score") or "",
                r.get("exempt") or "—",
            ]))
        self.table.set_rows(data, empty_text="还没有专项技能体测成绩，先在上方导入")
        self.count_label.configure(text="共 %d 条专项技能体测记录" % len(rows))

    def _reset(self):
        self.kw_var.set("")
        self.school_var.set("全部学校")
        self.grade_var.set("全部年级")
        self.refresh()

    # ---------- 导入 ----------
    def _choose_file(self):
        path = filedialog.askopenfilename(
            parent=self, title="选择专项技能体测 Excel",
            filetypes=[("Excel 文件", "*.xlsx *.xlsm"), ("CSV 文件", "*.csv"),
                       ("所有文件", "*.*")])
        if not path:
            return
        self.file_path = path
        self.file_var.set(os.path.basename(path))

    def _download_template(self):
        try:
            path = helpers.unique_path(config.TEMPLATE_DIR, "专项技能体测导入模板.xlsx")
            exporter.write_import_template("skill", path)
        except Exception as exc:
            messagebox.showerror("生成模板失败", str(exc), parent=self)
            return
        W.toast(self, "模板已生成")
        helpers.open_in_explorer(path)

    def _start_import(self):
        exam_date = self.date_picker.get()
        if not helpers.is_valid_exam_date(exam_date):
            messagebox.showwarning("请选择考试时间", "请选择考试时间的年和月。", parent=self)
            return
        if not self.file_path:
            messagebox.showwarning("还没选文件", "请先选择专项技能体测 Excel。", parent=self)
            return

        def work(cb):
            return importer.validate_skill(self.file_path, exam_date, cb)

        W.run_with_progress(self, "正在校验专项技能体测",
                            work, on_done=lambda r: self._handle_result(r, exam_date),
                            on_error=lambda e: messagebox.showerror("导入失败", str(e),
                                                                    parent=self),
                            message="正在读取并校验数据…")

    def _handle_result(self, result, exam_date):
        valid, conflicts, errors = result["valid"], result["conflicts"], result["errors"]
        self.app.last_import_errors = errors
        label = helpers.format_exam_date(exam_date)

        if not valid and not conflicts:
            dlg = ImportResultDialog(
                self, title="专项技能体测导入校验结果", total=result["total"],
                ok_count=0, errors=errors, extra="没有可导入的数据，请检查文件内容。",
                on_confirm=None, error_title="专项技能体测异常数据 %s" % label)
            dlg.show()
            if errors:
                W.auto_export_errors(self, errors, title="专项技能体测异常数据 %s" % label,
                                     default_name="专项技能异常_%s.xlsx" % helpers.timestamp())
            return

        overwrite = True
        if conflicts:
            idx = W.ask_three(
                self, "这些学生已有专项技能成绩",
                "本次文件中有 %d 名学生系统里已存在专项技能体测记录。\n\n"
                "· 覆盖：用新数据替换旧记录\n· 跳过：保留旧记录，只导入新增学生" %
                len(conflicts), ["覆盖已有记录", "跳过已有记录", "取消"])
            if idx is None:
                return
            overwrite = (idx == 0)

        def do_commit():
            def work(cb):
                return importer.commit_skill(valid, conflicts, overwrite=overwrite,
                                             progress_cb=cb)

            def done(res):
                ins, upd, skip = res
                messagebox.showinfo(
                    "导入完成",
                    "考试时间：%s\n\n新增：%d 条\n覆盖更新：%d 条\n跳过：%d 条\n"
                    "异常未导入：%d 行" % (label, ins, upd, skip, len(errors)),
                    parent=self)
                self.refresh()
                self.app.refresh_home_later()

            W.run_with_progress(self, "正在写入专项技能成绩", work, on_done=done,
                                on_error=lambda e: messagebox.showerror("写入失败",
                                                                        str(e),
                                                                        parent=self))

        dlg = ImportResultDialog(
            self, title="专项技能体测导入校验结果", total=result["total"],
            ok_count=len(valid) + (len(conflicts) if overwrite else 0), errors=errors,
            extra="考试时间 %s；已有记录 %d 条（%s）。" %
                  (label, len(conflicts), "将覆盖" if overwrite else "将跳过"),
            on_confirm=do_commit if (valid or (conflicts and overwrite)) else None,
            error_title="专项技能体测异常数据 %s" % label)
        dlg.show()
        if errors:
            W.auto_export_errors(self, errors, title="专项技能体测异常数据 %s" % label,
                                 default_name="专项技能异常_%s.xlsx" % helpers.timestamp())

    # ---------- 编辑 / 删除 / 导出 ----------
    def _open_edit(self, iid):
        rec = self._cache.get(iid)
        if not rec:
            return
        SkillEditDialog(self, rec, on_saved=self.refresh)

    def _delete_selected(self):
        sel = self.table.tree.selection()
        if not sel:
            messagebox.showwarning("还没选中", "请先在列表里选中要删除的记录。",
                                   parent=self)
            return
        rec = self._cache.get(sel[0])
        if not rec:
            return
        if not W.double_confirm(
                self, "删除专项技能成绩",
                "将删除 %s（%s）的专项技能体测记录，删除后无法恢复。" %
                (rec.get("name") or "", rec.get("exam_label") or ""), word="删除记录"):
            return
        if not W.ask_op(self, "删除需要二次密码", "请输入二次密码以确认删除："):
            return
        db.delete_skill(rec["id"])
        W.toast(self, "已删除该条记录")
        self.refresh()
        self.app.refresh_home_later()

    def _export(self):
        school = "" if self.school_var.get() in ("", "全部学校") else self.school_var.get()
        grade = "" if self.grade_var.get() in ("", "全部年级") else self.grade_var.get()
        path = filedialog.asksaveasfilename(
            parent=self, title="导出专项技能体测成绩", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="专项技能体测_%s.xlsx" % helpers.timestamp(),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return

        def work(cb):
            cb(1, 2, "正在生成 Excel…")
            out = exporter.export_skill(path, school=school, grade=grade)
            cb(2, 2, "完成")
            return out

        def done(out):
            W.toast(self, "已导出专项技能体测成绩")
            if W.confirm(self, "导出完成", "文件已保存到：\n%s\n\n是否立即打开？" % out):
                helpers.open_in_explorer(out)

        W.run_with_progress(self, "正在导出专项技能成绩", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("导出失败", str(e),
                                                                    parent=self),
                            message="正在生成 Excel，请稍候…")


class SkillEditDialog(tk.Toplevel):
    """修改专项技能得分 / 免考（需二次密码）"""

    def __init__(self, parent, record, on_saved=None):
        super().__init__(parent)
        self.parent_page = parent
        self.record = record
        self.on_saved = on_saved
        self.title("修改专项技能体测 - %s" % (record.get("name") or ""))
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        W.label(body, "%s  %s" % (record.get("test_no") or "", record.get("name") or ""),
                size=13, bold=True, bg=C["card"]).pack(anchor="w")
        W.label(body, "%s · %s · %s · 考试时间 %s" % (
            record.get("school") or "—", record.get("class_name") or "—",
            record.get("grade_display") or "—", record.get("exam_label") or "—"),
            size=9, color=C["text_mute"], bg=C["card"]).pack(anchor="w", pady=(4, 14))

        self.score_var = tk.StringVar(value=record.get("score") or "")
        self.exempt_var = tk.StringVar(value=record.get("exempt") or "")
        for label, var, values in ((config.SKILL_SCORE_LABEL, self.score_var, None),
                                   ("免考", self.exempt_var, config.SKILL_EXEMPT_OPTIONS)):
            r = tk.Frame(body, bg=C["card"])
            r.pack(fill="x", pady=6)
            tk.Label(r, text=label, font=F(10), bg=C["card"], fg=C["text_sub"],
                     width=16, anchor="w").pack(side="left")
            if values is None:
                W.make_entry(r, var, width=18).pack(side="left", ipady=6)
            else:
                combo = W.make_combo(r, values, var, width=16)
                combo.pack(side="left")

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
            self.tip.configure(text="请填写专项技能体测得分（免考也要填固定分）")
            return
        if not W.ask_op(self, "修改需要二次密码", "请输入二次密码以保存修改："):
            return
        db.update_skill(self.record["id"], {"score": score,
                                            "exempt": self.exempt_var.get().strip()})
        W.toast(self.parent_page, "已保存修改")
        if self.on_saved:
            self.on_saved()
        self.destroy()
