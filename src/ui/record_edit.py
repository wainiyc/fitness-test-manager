# -*- coding: utf-8 -*-
"""
ui/record_edit.py —— 成绩查询页「补录 / 修改单条记录」弹窗（V5.2.0）
------------------------------------------------------------------
补录不绑定考试批次：
  * 界面不选考试时间，统一标记为「手动记录」（库里 manual=1）
  * 内部仍按「年级 + 时期」推算一个年月用于归档与时期判定，但不对外展示
  * 编辑已有导入记录时，保留它原有的考试时间与 manual=0
"""
import tkinter as tk
from tkinter import ttk

import config
import db
from ui import widgets as W
from utils import helpers

C = config.COLORS
F = config.font
STAGE_INDEX = {"初一": 0, "初二": 1, "初三": 2}


def default_exam_date(grade, stage, semester=""):
    """按「年级 + 时期」推算一个归档用的年月（不对外展示）。"""
    grade = helpers.normalize_grade(grade)
    try:
        start = int(grade[:4])
    except (TypeError, ValueError):
        start = 0
    if not start or stage not in STAGE_INDEX:
        return ""
    year = start + STAGE_INDEX[stage]
    if semester == "下学期":
        return "%04d-05" % (year + 1)
    return "%04d-10" % year


class _BaseRecordDialog(tk.Toplevel):
    kind = ""
    title_text = ""

    def __init__(self, parent, student, stage, record=None, on_saved=None,
                 semester="", label=""):
        super().__init__(parent)
        self.parent_page = parent
        self.student = dict(student)
        self.stage = stage
        self.semester = semester
        self.record = dict(record) if record else None
        self.on_saved = on_saved
        self.label = label or self.title_text

        self.title("%s - %s %s" % ("修改" if record else "补录", self.label,
                                   self.student.get("name") or ""))
        self.configure(bg=C["card"])
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        self.resizable(False, True)
        self._build()

    # ---------- 界面骨架 ----------
    def _build(self):
        head = tk.Frame(self, bg=C["card"])
        head.pack(fill="x", padx=24, pady=(16, 4))
        W.label(head, "%s　%s" % (self.student.get("test_no") or "",
                                 self.student.get("name") or ""),
                size=14, bold=True, bg=C["card"]).pack(anchor="w")
        info = "%s · %s · %s · 年级 %s" % (
            self.student.get("school") or "—", self.student.get("class_name") or "—",
            self.student.get("gender") or "—",
            helpers.grade_display(self.student.get("grade")))
        W.label(head, info, size=9, color=C["text_mute"], bg=C["card"]).pack(
            anchor="w", pady=(3, 0))

        tag_row = tk.Frame(head, bg=C["card"])
        tag_row.pack(anchor="w", pady=(8, 0))
        W.label(tag_row, self.label, size=10, bold=True, color=C["primary"],
                bg=C["primary_light"], padx=10, pady=3).pack(side="left")
        if self.record and not self.record.get("manual"):
            W.label(tag_row, "导入记录 · %s" % helpers.format_exam_date(
                self.record.get("exam_date")), size=9, color=C["text_mute"],
                bg=C["card"]).pack(side="left", padx=10)
        else:
            W.label(tag_row, "手动记录（不绑定考试批次）", size=9,
                    color=C["text_mute"], bg=C["card"]).pack(side="left", padx=10)
        W.hline(self, pady=8)

        scroll = W.ScrollFrame(self, bg=C["card"])
        scroll.pack(fill="both", expand=True, padx=22, pady=2)
        body = tk.Frame(scroll.inner, bg=C["card"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        self._build_fields(body)

        self.tip = W.label(self, "", size=9, color=C["danger"], bg=C["card"])
        self.tip.pack(anchor="w", padx=26, pady=(6, 0))

        btns = tk.Frame(self, bg=C["card"])
        btns.pack(fill="x", padx=24, pady=(8, 16))
        W.make_button(btns, "保存（需二次密码）", self._save, kind="primary").pack(
            side="right")
        W.make_button(btns, "取消", self.destroy, kind="secondary").pack(
            side="right", padx=8)
        if self.record:
            W.make_button(btns, "删除本条", self._delete, kind="ghost").pack(side="left")

    def _row(self, parent, index, label, widget_factory, width=15):
        tk.Label(parent, text=label, font=F(10), bg=C["card"], fg=C["text_sub"],
                 anchor="e", width=width).grid(row=index, column=0, sticky="e",
                                               pady=4, padx=(4, 10))
        w = widget_factory(parent)
        w.grid(row=index, column=1, sticky="ew", pady=4, padx=(0, 10), ipady=3)
        return w

    # ---------- 子类实现 ----------
    def _build_fields(self, body):
        raise NotImplementedError

    def _collect(self):
        raise NotImplementedError

    # ---------- 公共动作 ----------
    def _manual_flag(self):
        if self.record:
            return int(self.record.get("manual") or 0)
        return 1

    def _archive_date(self):
        if self.record and self.record.get("exam_date"):
            return self.record["exam_date"]
        return default_exam_date(self.student.get("grade"), self.stage, self.semester)

    def _delete(self):
        if not W.double_confirm(self, "删除这条记录",
                                "将删除 %s 的这条成绩记录，删除后无法恢复。"
                                % self.label, word="删除记录"):
            return
        if not W.ask_op(self, "删除需要二次密码", "请输入二次密码以确认删除："):
            return
        if self.kind == "sport":
            db.delete_score(self.record["id"])
        elif self.kind == "daily":
            db.delete_daily(self.record["id"])
        else:
            db.delete_skill(self.record["id"])
        W.toast(self.parent_page, "已删除该条记录")
        if self.on_saved:
            self.on_saved()
        self.destroy()

    def _save(self):
        values = self._collect()
        if values is None:
            return
        exam_date = self._archive_date()
        if not exam_date:
            self.tip.configure(text="该生年级缺失，算不出所属时期，请先补全学生信息")
            return
        stage = helpers.stage_of(self.student.get("grade"), exam_date)
        if self.kind != "skill":
            if stage != self.stage:
                self.tip.configure(text="归档时期「%s」与要编辑的「%s」不一致，"
                                        "请检查学生年级" % (stage or "—", self.stage))
                return
            if self.kind == "daily":
                sem = helpers.semester_of(exam_date)
                if sem != self.semester:
                    self.tip.configure(text="归档学期「%s」与要编辑的「%s」不一致"
                                            % (sem, self.semester))
                    return
        if not W.ask_op(self, "保存需要二次密码", "请输入二次密码以保存："):
            return

        manual = self._manual_flag()
        if self.kind == "sport":
            row = {"test_no": self.student.get("test_no"), "exam_date": exam_date,
                   "stage": stage, "manual": manual}
            row.update(values)
            db.upsert_scores([row], overwrite=True)
        elif self.kind == "daily":
            row = {"id_card": helpers.normalize_id_card(self.student.get("id_card")),
                   "test_no": self.student.get("test_no") or "",
                   "name": self.student.get("name") or "",
                   "school": self.student.get("school") or "",
                   "class_name": self.student.get("class_name") or "",
                   "gender": self.student.get("gender") or "",
                   "grade": helpers.normalize_grade(self.student.get("grade")),
                   "exam_date": exam_date, "stage": stage,
                   "semester": helpers.semester_of(exam_date), "manual": manual}
            row.update(values)
            db.upsert_daily([row], overwrite=True)
        else:
            row = {"id_card": helpers.normalize_id_card(self.student.get("id_card")),
                   "test_no": self.student.get("test_no") or "",
                   "name": self.student.get("name") or "",
                   "school": self.student.get("school") or "",
                   "class_name": self.student.get("class_name") or "",
                   "gender": self.student.get("gender") or "",
                   "grade": helpers.normalize_grade(self.student.get("grade")),
                   "exam_date": exam_date, "manual": manual}
            row.update(values)
            db.upsert_skill([row], overwrite=True)
        W.toast(self.parent_page, "已保存（手动记录）")
        if self.on_saved:
            self.on_saved()
        self.destroy()


class SportRecordDialog(_BaseRecordDialog):
    kind = "sport"
    title_text = "体测成绩"

    def _build_fields(self, body):
        rec = self.record or {}
        self.vars = {}
        for i, (col, header) in enumerate(config.EDIT_FIELDS):
            var = tk.StringVar(value=rec.get(col) or "")
            self.vars[col] = var
            if col == config.EXEMPT_FIELD:
                cb = ttk.Combobox(body, textvariable=var, font=F(10),
                                  values=config.EXEMPT_OPTIONS)
                self._row(body, i, header, lambda p, w=cb: w)
            else:
                self._row(body, i, header,
                          lambda p, v=var: W.make_entry(p, v, width=18))
        W.label(body, "成绩按原样保存为文本（可填 8'30\" 这类分秒格式）；"
                      "留空表示该项无成绩。补录不占考试批次，标记为「手动记录」。",
                size=9, color=C["text_mute"], bg=C["card"], wraplength=440,
                justify="left").grid(row=len(config.EDIT_FIELDS), column=0,
                                     columnspan=2, sticky="w", pady=(8, 4))

    def _collect(self):
        values = {col: var.get().strip() for col, var in self.vars.items()}
        if not any(values.values()):
            self.tip.configure(text="至少填一项成绩，或标一个免考")
            return None
        return values


class DailyRecordDialog(_BaseRecordDialog):
    kind = "daily"
    title_text = "日常考核"

    def _build_fields(self, body):
        rec = self.record or {}
        self.score_var = tk.StringVar(value=rec.get("score") or "")
        self.remark_var = tk.StringVar(value=rec.get("remark") or "")
        self._row(body, 0, "日常考核成绩",
                  lambda p: W.make_entry(p, self.score_var, width=18))
        self._row(body, 1, "备注", lambda p: W.make_entry(p, self.remark_var, width=18))
        W.label(body, "成绩填 0 也算已录入；补录不占上传批次，标记为「手动记录」。",
                size=9, color=C["text_mute"], bg=C["card"], wraplength=440,
                justify="left").grid(row=2, column=0, columnspan=2, sticky="w",
                                     pady=(8, 4))

    def _collect(self):
        score = self.score_var.get().strip()
        if not score:
            self.tip.configure(text="请填写日常考核成绩")
            return None
        return {"score": score, "remark": self.remark_var.get().strip()}


class SkillRecordDialog(_BaseRecordDialog):
    kind = "skill"
    title_text = "专项技能体测"

    def _build_fields(self, body):
        rec = self.record or {}
        self.score_var = tk.StringVar(value=rec.get("score") or "")
        self.exempt_var = tk.StringVar(value=rec.get("exempt") or "")
        self._row(body, 0, config.SKILL_SCORE_LABEL,
                  lambda p: W.make_entry(p, self.score_var, width=18))
        cb = ttk.Combobox(body, textvariable=self.exempt_var, font=F(10),
                          values=config.SKILL_EXEMPT_OPTIONS)
        self._row(body, 1, "免考", lambda p, w=cb: w)
        W.label(body, "专项技能每人一条（初三下学期）；免考也要填固定分；"
                      "补录标记为「手动记录」。", size=9, color=C["text_mute"],
                bg=C["card"], wraplength=440, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 4))

    def _collect(self):
        score = self.score_var.get().strip()
        if not score:
            self.tip.configure(text="请填写专项技能体测得分（免考也要填固定分）")
            return None
        return {"score": score, "exempt": self.exempt_var.get().strip()}
