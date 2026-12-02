# -*- coding: utf-8 -*-
"""
ui/students.py —— 学生管理
------------------------------------------------------------------
列表查询、单条新增/修改/删除、Excel 批量导入（校验后入库 + 报错表导出）。
"""
import os
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox

import config
import db
from ui import widgets as W
from utils import exporter, helpers, importer

C = config.COLORS
F = config.font

STUDENT_COLUMNS = [
    ("test_no", "测试号", 105, "center"),
    ("name", "姓名", 85, "center"),
    ("gender", "性别", 50, "center"),
    ("grade", "年级", 78, "center"),
    ("force", "标记", 82, "center"),
    ("class_name", "班级", 110, "w"),
    ("school", "学校", 140, "w"),
]

FORCED_LABEL = "强行注册"


class StudentsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._rows_cache = {}
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "学生管理", "维护学生基础信息，支持 Excel 批量导入",
                        bg=C["bg"]).pack(fill="x")

        # 工具栏
        bar = W.Card(wrap, padding=14)
        bar.pack(fill="x", pady=(14, 10))
        row1 = tk.Frame(bar.body, bg=C["card"])
        row1.pack(fill="x")

        W.label(row1, "搜索", size=10, color=C["text_sub"]).pack(side="left")
        self.kw_var = tk.StringVar()
        entry = W.make_entry(row1, self.kw_var, width=22)
        entry.pack(side="left", padx=(8, 14), ipady=6)
        entry.bind("<KeyRelease>", lambda e: self._debounce())
        entry.bind("<Return>", lambda e: self.refresh())

        W.label(row1, "学校", size=10, color=C["text_sub"]).pack(side="left")
        self.school_var = tk.StringVar(value="全部学校")
        self.school_combo = W.make_combo(row1, ["全部学校"], self.school_var, width=16)
        self.school_combo.pack(side="left", padx=(6, 12))
        self.school_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        W.label(row1, "年级", size=10, color=C["text_sub"]).pack(side="left")
        self.grade_var = tk.StringVar(value="全部年级")
        self.grade_combo = W.make_combo(row1, ["全部年级"], self.grade_var, width=10)
        self.grade_combo.pack(side="left", padx=(6, 12))
        self.grade_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        W.make_button(row1, "查询", self.refresh, kind="secondary", size=10,
                      pady=6).pack(side="left")
        W.make_button(row1, "重置", self._reset, kind="ghost", size=10,
                      pady=6).pack(side="left", padx=6)

        row2 = tk.Frame(bar.body, bg=C["card"])
        row2.pack(fill="x", pady=(10, 0))
        W.label(row2, "双击某行可修改；删除学生会同时删除其成绩记录", size=9,
                color=C["text_mute"], bg=C["card"]).pack(side="left")
        W.make_button(row2, "导入 Excel", self._import_excel, kind="primary", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row2, "新增学生", lambda: self._open_dialog(), kind="success",
                      size=10, pady=6).pack(side="right", padx=4)
        W.make_button(row2, "查询成绩", self._goto_query, kind="ghost", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row2, "删除", self._delete_selected, kind="secondary", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row2, "修改", self._edit_selected, kind="secondary", size=10,
                      pady=6).pack(side="right", padx=4)
        W.make_button(row2, "导出学生信息", self._export_students, kind="ghost", size=10,
                      pady=6).pack(side="right", padx=4)

        # 表格
        table_card = tk.Frame(wrap, bg=C["card"])
        table_card.pack(fill="both", expand=True)
        self.table = W.DataTable(table_card, STUDENT_COLUMNS, height=16,
                                 on_double=lambda iid: self._open_dialog(iid))
        self.table.pack(fill="both", expand=True)

        foot = tk.Frame(wrap, bg=C["bg"])
        foot.pack(fill="x", pady=(8, 0))
        self.count_label = W.label(foot, "", size=9, color=C["text_mute"], bg=C["bg"])
        self.count_label.pack(side="left")
        W.label(foot, "年级填「2023级」这种写法（= 初一入学年份），成绩时期由它推算",
                size=9, color=C["text_mute"], bg=C["bg"]).pack(side="right")

    # ---------- 数据 ----------
    def _debounce(self):
        if getattr(self, "_after_id", None):
            self.after_cancel(self._after_id)
        self._after_id = self.after(350, self.refresh)

    def _reset(self):
        self.kw_var.set("")
        self.school_var.set("全部学校")
        self.grade_var.set("全部年级")
        self.refresh()

    def refresh(self):
        self._refresh_filters()
        school = "" if self.school_var.get() in ("", "全部学校") else self.school_var.get()
        grade = "" if self.grade_var.get() in ("", "全部年级") else self.grade_var.get()
        rows = db.list_students(keyword=self.kw_var.get().strip(), school=school, grade=grade)
        self._rows_cache = {str(r["id"]): r for r in rows}
        data = []
        for r in rows:
            data.append((str(r["id"]), [
                r["test_no"], r["name"], r["gender"] or "—",
                helpers.grade_display(r["grade"]),
                FORCED_LABEL if r["force_flag"] else "—",
                r["class_name"] or "—", r["school"] or "—",
            ]))
        self.table.set_rows(data, empty_text="还没有学生，点右上角【导入 Excel】或【新增学生】开始")
        total = db.count_students(keyword=self.kw_var.get().strip(), school=school, grade=grade)
        self.count_label.configure(text="共 %d 名学生（最多显示 2000 条）" % total)

    def _refresh_filters(self):
        schools = ["全部学校"] + db.distinct_values("school")
        grades = ["全部年级"] + db.distinct_values("grade")
        self.school_combo.configure(values=schools)
        self.grade_combo.configure(values=grades)
        if self.school_var.get() not in schools:
            self.school_var.set("全部学校")
        if self.grade_var.get() not in grades:
            self.grade_var.set("全部年级")

    def _selected_student(self):
        iid = self.table.selected_iid()
        if not iid:
            messagebox.showinfo("提示", "请先在列表中选中一名学生。", parent=self)
            return None
        return self._rows_cache.get(iid)

    # ---------- 增删改 ----------
    def _open_dialog(self, iid=None):
        student = self._rows_cache.get(iid) if iid else None
        StudentDialog(self, student=student, on_saved=self.refresh)

    def _edit_selected(self):
        row = self._selected_student()
        if row:
            self._open_dialog(str(row["id"]))

    def _delete_selected(self):
        row = self._selected_student()
        if not row:
            return
        score_count = len(db.get_scores_by_test_no(row["test_no"]))
        msg = ("确定删除学生【%s %s】吗？\n\n该学生名下有 %d 条成绩记录，将被一并删除。"
               % (row["test_no"], row["name"], score_count))
        if not W.double_confirm(self, "删除学生", msg, word="删除该学生及其成绩"):
            return
        try:
            db.delete_student(row["id"], with_scores=True)
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc), parent=self)
            return
        W.toast(self, "已删除 %s" % row["name"])
        self.refresh()
        self.app.refresh_home_later()

    def _goto_query(self):
        row = self._selected_student()
        if not row:
            return
        self.app.show_page("query", test_no=row["test_no"])

    # ---------- 导入 ----------
    def _import_excel(self):
        path = filedialog.askopenfilename(
            title="选择学生名单 Excel",
            filetypes=[("Excel 文件", "*.xlsx *.xlsm"), ("CSV 文件", "*.csv"), ("所有文件", "*.*")],
            parent=self)
        if not path:
            return

        def work(cb):
            return importer.validate_students(path, cb)

        def done(result):
            self._show_import_result(result)

        def failed(exc):
            messagebox.showerror("导入失败", str(exc), parent=self)

        W.run_with_progress(self, "正在校验学生名单", work, on_done=done,
                            on_error=failed, message="正在读取并校验 Excel…")

    def _show_import_result(self, result):
        valid = result["valid"]
        same = result.get("same") or []
        differ = result.get("differ") or []
        errors = result["errors"]
        self.app.last_import_errors = errors
        extra = ("7 项信息完全一致的 %d 名学生已在系统中，不再重复导入。" % len(same)
                 if same else "校验通过的学生将写入数据库；有问题的行不会入库。")
        hint = ("有 %d 名学生与系统信息不一致，已列入异常表；如确认以本次文件为准，"
                "点「以文件为准覆盖更新」并输入二次密码（整批生效）。" % len(differ)
                if differ else "")
        dlg = ImportResultDialog(
            self, title="学生导入校验结果",
            total=result["total"], ok_count=len(valid), errors=errors,
            extra=extra + " 身份证号校验不通过的行，可在导出的报错表「备注」列填「强行注册」后重新导入。",
            on_confirm=(lambda: self._commit_import(valid)) if valid else None,
            error_title="学生导入报错表", extra_columns=["备注"],
            stats_extra=[("完全一致", len(same), C["success"]),
                         ("信息不一致", len(differ), C["warning"])],
            on_update=(lambda: self._apply_updates(differ)) if differ else None,
            update_text="以文件为准覆盖更新",
            update_hint=hint)
        dlg.show()
        if errors:
            W.auto_export_errors(self, errors, title="学生导入异常数据",
                                 default_name="学生导入异常_%s.xlsx" % helpers.timestamp(),
                                 extra_columns=["备注"])

    def _apply_updates(self, differ):
        """整批覆盖更新学生信息（需二次密码）"""
        if not differ:
            return
        if not W.ask_op(self, "覆盖更新需要二次密码",
                                    "将按文件覆盖 %d 名学生的信息，请输入二次密码：" % len(differ)):
            return

        rows = []
        for d in differ:
            data = dict(d["data"])
            data["force_flag"] = 0
            data["force_reason"] = ""
            rows.append({"student_id": d["student_id"], "data": data})

        def work(cb):
            cb(1, 2, "正在更新学生信息…")
            res = importer.apply_student_updates(rows)
            cb(2, 2, "完成")
            return res

        def done(res):
            msg = "已更新 %d 名学生" % res["updated"]
            if res["cascade_scores"]:
                msg += "\n同步修改成绩记录：%d 条" % res["cascade_scores"]
            if res["force_cleared"]:
                msg += "\n清除强行注册标记：%d 人" % res["force_cleared"]
            if res["skipped"]:
                msg += "\n跳过 %d 条：\n" % len(res["skipped"]) + "\n".join(
                    "· %s：%s" % item for item in res["skipped"][:10])
            messagebox.showinfo("覆盖更新完成", msg, parent=self)
            self.refresh()
            self.app.refresh_home_later()

        W.run_with_progress(self, "正在覆盖更新学生信息", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("更新失败", str(e),
                                                                    parent=self))

    def _export_students(self):
        """导出系统内学生完整信息（按当前筛选条件）"""
        school = "" if self.school_var.get() in ("", "全部学校") else self.school_var.get()
        grade = "" if self.grade_var.get() in ("", "全部年级") else self.grade_var.get()
        path = filedialog.asksaveasfilename(
            parent=self, title="保存学生信息表", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="学生信息_%s.xlsx" % helpers.timestamp(),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        keyword = self.kw_var.get().strip()

        def work(cb):
            cb(1, 2, "正在生成 Excel…")
            out = exporter.export_students(path, school=school, grade=grade,
                                            keyword=keyword)
            cb(2, 2, "完成")
            return out

        def done(out):
            W.toast(self, "学生信息已导出")
            if W.confirm(self, "导出完成", "文件已保存到：\n%s\n\n是否立即打开？" % out):
                helpers.open_in_explorer(out)

        W.run_with_progress(self, "正在导出学生信息", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("导出失败", str(e),
                                                                    parent=self),
                            message="正在生成 Excel，请稍候…")

    def _commit_import(self, valid):
        def work(cb):
            cb(1, 2, "正在写入数据库…")
            n = importer.commit_students(valid)
            cb(2, 2, "完成")
            return n

        def done(n):
            W.toast(self, "成功导入 %d 名学生" % n)
            self.refresh()
            self.app.refresh_home_later()

        W.run_with_progress(self, "正在写入数据库", work, on_done=done,
                            on_error=lambda e: messagebox.showerror("写入失败", str(e), parent=self))


class StudentDialog(tk.Toplevel):
    """新增 / 修改学生"""

    def __init__(self, parent, student=None, on_saved=None):
        super().__init__(parent)
        self.parent_page = parent
        self.student = student
        self.on_saved = on_saved
        self.title("修改学生信息" if student else "新增学生")
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self._build()
        self._center(parent)

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_toplevel()
        w, h = self.winfo_width(), self.winfo_height()
        x = pw.winfo_rootx() + (pw.winfo_width() - w) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - h) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _build(self):
        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=28, pady=22)

        W.label(body, "修改学生信息" if self.student else "新增学生", size=15,
                bold=True).pack(anchor="w")
        W.label(body, "7 项全部必填；测试号与身份证号在系统中都必须唯一", size=9,
                color=C["text_mute"]).pack(anchor="w", pady=(4, 14))

        form = tk.Frame(body, bg=C["card"])
        form.pack(fill="x")

        self.vars = {}
        fields = [
            ("test_no", "测试号", True),
            ("name", "姓名", True),
            ("id_card", "身份证号", True),
            ("gender", "性别", True),
            ("class_name", "班级", True),
            ("grade", "年级", True),
            ("school", "学校", True),
        ]
        for key, text, required in fields:
            row = tk.Frame(form, bg=C["card"])
            row.pack(fill="x", pady=5)
            tk.Label(row, text=("* " if required else "   ") + text, font=F(10),
                     bg=C["card"], fg=C["text_sub"], width=10, anchor="w").pack(side="left")
            var = tk.StringVar()
            self.vars[key] = var
            if key == "gender":
                combo = W.make_combo(row, config.GENDERS + [""], var, width=24,
                                     state="readonly")
                combo.pack(side="left", fill="x", expand=True, ipady=3)
            else:
                entry = W.make_entry(row, var, width=28)
                entry.pack(side="left", fill="x", expand=True, ipady=6)
                if key == "id_card":
                    entry.bind("<FocusOut>", self._auto_gender)
                if key == "test_no":
                    entry.bind("<FocusOut>", self._auto_grade)

        W.label(body, "年级填「2023级」= 初一入学年份；测试号以年份开头时自动带出",
                size=8, color=C["text_mute"], bg=C["card"]).pack(anchor="w", pady=(8, 0))

        self.force_var = tk.BooleanVar(
            value=bool(self.student and self.student["force_flag"]))
        W.make_check(body, "身份证号校验不通过，仍要注册（强行注册）", self.force_var,
                     bg=C["card"], size=10).pack(anchor="w", pady=(8, 0))
        W.label(body, "身份证号必须是 18 位且校验码正确、与性别一致；勾选后放行并打标记，"
                      "身份证号改正后取消勾选即可清除标记。",
                size=8, color=C["text_mute"], bg=C["card"], wraplength=430,
                justify="left").pack(anchor="w", pady=(2, 0))

        self.tip = tk.Label(body, text="", font=F(9), fg=C["danger"], bg=C["card"],
                            anchor="w")
        self.tip.pack(fill="x", pady=(10, 0))

        btns = tk.Frame(body, bg=C["card"])
        btns.pack(fill="x", pady=(12, 0))
        W.make_button(btns, "保存", self._save, kind="primary").pack(side="right")
        W.make_button(btns, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        if self.student:
            self.vars["test_no"].set(self.student["test_no"])
            self.vars["name"].set(self.student["name"])
            self.vars["id_card"].set(self.student["id_card"] or "")
            self.vars["gender"].set(self.student["gender"] or "")
            self.vars["class_name"].set(self.student["class_name"] or "")
            self.vars["grade"].set(self.student["grade"] or "")
            self.vars["school"].set(self.student["school"] or "")
            self.vars["grade"].set(self.student["grade"] or "")
        self.after(120, lambda: self.focus_force())

    def _auto_grade(self, _event=None):
        """测试号前 4 位像年份时自动带出年级（如 20230101 -> 2023级）。"""
        if self.vars["grade"].get():
            return
        grade = helpers.guess_grade_from_test_no(self.vars["test_no"].get())
        if grade:
            self.vars["grade"].set(grade)

    def _auto_gender(self, _event=None):
        if self.vars["gender"].get():
            return
        g = helpers.gender_from_id_card(self.vars["id_card"].get())
        if g:
            self.vars["gender"].set(g)

    def _save(self):
        data = {k: v.get().strip() for k, v in self.vars.items()}
        if not data["test_no"]:
            self.tip.configure(text="请填写测试号")
            return
        if not data["name"]:
            self.tip.configure(text="请填写姓名")
            return
        missing = [(k, label) for k, label in (("id_card", "身份证号"), ("gender", "性别"),
                                               ("class_name", "班级"), ("grade", "年级"),
                                               ("school", "学校")) if not data[k]]
        if missing:
            self.tip.configure(text="请填写：" + "、".join(x[1] for x in missing))
            return
        forced = bool(self.force_var.get())
        err = helpers.check_id_card(data["id_card"], data.get("gender", ""))
        if err and not forced:
            self.tip.configure(text=err + "；如确需注册，请勾选下方「强行注册」")
            return
        data["force_flag"] = 1 if (err and forced) else 0
        data["force_reason"] = err if (err and forced) else ""
        grade = helpers.normalize_grade(data.get("grade"))
        if not grade:
            self.tip.configure(text="请填写年级，如「2023级」（= 初一入学年份）")
            return
        data["grade"] = grade
        try:
            if self.student:
                db.update_student(self.student["id"], data)
            else:
                db.add_student(data)
        except ValueError as exc:
            self.tip.configure(text=str(exc))
            return
        except sqlite3.IntegrityError:
            self.tip.configure(text="测试号或身份证号与已有学生重复，请检查")
            return
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self)
            return
        if self.on_saved:
            self.on_saved()
        W.toast(self.parent_page, "已保存学生 %s" % data["name"])
        self.destroy()


class ImportResultDialog(tk.Toplevel):
    """
    导入校验结果弹窗：
      显示总数/通过/报错，可导出报错表，通过则允许确认导入。
    """

    def __init__(self, parent, title, total, ok_count, errors, extra="",
                 on_confirm=None, error_title="导入报错表", extra_columns=None,
                 stats_extra=None, on_update=None, update_text="",
                 update_hint=""):
        super().__init__(parent)
        self.parent_page = parent
        self.errors = errors
        self.on_confirm = on_confirm
        self.error_title = error_title
        self.extra_columns = extra_columns
        self.stats_extra = stats_extra or []
        self.on_update = on_update
        self.update_text = update_text
        self.update_hint = update_hint
        self.title(title)
        self.configure(bg=C["card"])
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.resizable(False, False)

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=28, pady=22)
        W.label(body, title, size=15, bold=True).pack(anchor="w")

        stats = tk.Frame(body, bg=C["card"])
        stats.pack(fill="x", pady=(14, 8))
        self._stat(stats, "总行数", total, C["text"]).pack(side="left", padx=(0, 24))
        self._stat(stats, "校验通过", ok_count, C["success"]).pack(side="left", padx=(0, 24))
        self._stat(stats, "问题行", len(errors), C["danger"] if errors else C["text_mute"]).pack(
            side="left")
        for label, value, color in self.stats_extra:
            self._stat(stats, label, value, color).pack(side="left", padx=(24, 0))

        if extra:
            W.label(body, extra, size=9, color=C["text_sub"], wraplength=560,
                    justify="left").pack(anchor="w", pady=(0, 8))
        if self.update_hint:
            W.label(body, self.update_hint, size=9, color=C["warning"],
                    wraplength=560, justify="left").pack(anchor="w", pady=(0, 8))

        if errors:
            W.label(body, "问题明细（前 8 条）：", size=9, color=C["text_mute"]).pack(anchor="w")
            listbox = tk.Listbox(body, height=8, width=68, font=F(9), bd=0,
                                 highlightthickness=1, highlightbackground=C["border"],
                                 bg="#FFF9F9", fg=C["text_sub"], activestyle="none")
            listbox.pack(fill="x", pady=(4, 8))
            for e in errors[:8]:
                listbox.insert("end", "第 %s 行：%s" % (e.get("row", ""), e.get("reason", "")))
            if len(errors) > 8:
                listbox.insert("end", "…… 共 %d 条问题，请导出报错表查看" % len(errors))

        btns = tk.Frame(body, bg=C["card"])
        btns.pack(fill="x", pady=(8, 0))
        if on_confirm and (ok_count > 0):
            W.make_button(btns, "确认导入", self._confirm, kind="primary").pack(side="right")
        else:
            W.make_button(btns, "关闭", self.destroy, kind="secondary").pack(side="right")
        if self.on_update:
            W.make_button(btns, self.update_text or "以文件为准覆盖更新",
                          self._do_update, kind="success").pack(side="right", padx=8)
        if errors:
            W.make_button(btns, "导出报错表", self._export_errors, kind="ghost").pack(
                side="right", padx=8)
        W.make_button(btns, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        w, h = max(self.winfo_width(), 680), self.winfo_height()
        x = pw.winfo_rootx() + (pw.winfo_width() - w) // 2
        y = pw.winfo_rooty() + 140
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _stat(self, parent, text, value, color):
        box = tk.Frame(parent, bg=C["card"])
        W.label(box, text, size=9, color=C["text_mute"]).pack(anchor="w")
        W.label(box, str(value), size=20, bold=True, color=color).pack(anchor="w")
        return box

    def _export_errors(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="保存报错表", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="%s_%s.xlsx" % (self.error_title, helpers.timestamp()),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        try:
            exporter.write_error_report(self.errors, path, title=self.error_title,
                                        extra_columns=self.extra_columns)
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc), parent=self)
            return
        W.toast(self.parent_page, "报错表已导出")
        helpers.open_in_explorer(path)

    def _do_update(self):
        """整批以文件为准更新（需密码，密码窗口由调用方弹）"""
        if not self.on_update:
            return
        self.grab_release()
        self.destroy()
        self.on_update()

    def _confirm(self):
        self.grab_release()
        self.destroy()
        if self.on_confirm:
            self.on_confirm()

    def show(self):
        self.wait_window(self)
