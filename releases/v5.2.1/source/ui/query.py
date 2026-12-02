# -*- coding: utf-8 -*-
"""
ui/query.py —— 成绩查询（V1.5.0）
------------------------------------------------------------------
按 身份证号 / 测试号 / 姓名 查询，结果页分区块展示：
  学生信息卡（含年级、年龄）→ 总得分走势 → 日常考核成绩 → 各次体测成绩卡
成绩卡中：总得分与总分评价同字号；各项目得分用醒目徽标显示。
"""
import tkinter as tk
from tkinter import messagebox, filedialog

import config
import db
from ui import widgets as W
from utils import exporter, helpers

C = config.COLORS
F = config.font

# 结果页展示的项目：(原始列, 得分列, 项目名)
DETAIL_ITEMS = [
    ("bmi", "bmi_score", "身高体重"),
    ("vital_capacity", "vital_capacity_score", "肺活量"),
    ("sit_reach", "sit_reach_score", "坐位体前屈"),
    ("standing_jump", "standing_jump_score", "立定跳远"),
    ("run_50m", "run_50m_score", "50米跑"),
]


class QueryPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._students = []
        self._current = None
        self._build()

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "成绩查询",
                        "输入身份证号/测试号/姓名，查看学生体测成绩与日常考核成绩",
                        bg=C["bg"]).pack(fill="x")

        search = W.Card(wrap, padding=16)
        search.pack(fill="x", pady=(14, 10))
        row = tk.Frame(search.body, bg=C["card"])
        row.pack(fill="x")

        self.mode_var = tk.StringVar(value="id_card")
        seg = tk.Frame(row, bg="#EEF2F9")
        seg.pack(side="left")
        for value, text in (("id_card", "身份证号"), ("test_no", "测试号"), ("name", "姓名")):
            tk.Radiobutton(seg, text=text, value=value, variable=self.mode_var,
                           indicatoron=False, font=F(10), bd=0, padx=16, pady=7,
                           bg="#EEF2F9", fg=C["text_sub"], selectcolor=C["primary"],
                           activebackground=C["primary_light"], cursor="hand2",
                           command=self._sync_mode).pack(side="left")

        self.search_entry = W.PlaceholderEntry(row, "请输入 18 位身份证号", size=11)
        self.search_entry.pack(side="left", padx=12, fill="x", expand=True)
        self.kw_var = self.search_entry.var
        self.search_entry.entry.bind("<Return>", lambda e: self.search())

        W.make_button(row, "查询", self.search, kind="primary", size=11,
                      pady=8).pack(side="right", padx=(8, 0))
        W.make_button(row, "清空", self._clear, kind="secondary", size=10,
                      pady=8).pack(side="right", padx=6)

        self._sync_mode()

        self.result = W.ScrollFrame(wrap, bg=C["bg"])
        self.result.pack(fill="both", expand=True)
        self._show_placeholder()

    def _sync_mode(self):
        hints = {
            "id_card": "请输入 18 位身份证号",
            "test_no": "请输入测试号（精确匹配）",
            "name": "请输入姓名，支持模糊查询",
        }
        self.search_entry.set_placeholder(hints.get(self.mode_var.get(), ""))

    def _clear(self):
        self.kw_var.set("")
        self._students = []
        self._current = None
        self._show_placeholder()
        self.search_entry.focus_set()

    def apply_preset(self, test_no=None, id_card=None, name=None):
        if test_no:
            self.mode_var.set("test_no")
            self.kw_var.set(test_no)
        elif id_card:
            self.mode_var.set("id_card")
            self.kw_var.set(id_card)
        elif name:
            self.mode_var.set("name")
            self.kw_var.set(name)
        self._sync_mode()
        self.search()

    # ---------- 查询 ----------
    def search(self):
        kw = self.kw_var.get().strip()
        if not kw:
            messagebox.showinfo("提示", "请输入查询内容。", parent=self)
            return
        mode = self.mode_var.get()
        try:
            if mode == "id_card":
                rows = db.find_students_by_card(kw)
                if not rows:
                    rows = db.find_students_by_name(kw)
            elif mode == "test_no":
                rows = db.find_students_by_no(kw)
            else:
                rows = db.find_students_by_name(kw)
        except Exception as exc:
            messagebox.showerror("查询失败", str(exc), parent=self)
            return

        self._students = list(rows)
        if not rows:
            self._show_empty("没有找到匹配的学生",
                             "请检查%s是否正确，或确认该学生已在【学生管理】中建档。" %
                             {"id_card": "身份证号", "test_no": "测试号",
                              "name": "姓名"}[mode])
            return
        self._render(self._students[0])

    # ---------- 结果渲染 ----------
    def _clear_result(self):
        for child in self.result.inner.winfo_children():
            child.destroy()

    def _show_placeholder(self):
        self._clear_result()
        box = tk.Frame(self.result.inner, bg=C["bg"])
        box.pack(fill="both", expand=True, pady=60)
        canvas = tk.Canvas(box, width=96, height=96, bg=C["bg"], highlightthickness=0)
        canvas.pack()
        W.rounded_rect(canvas, 8, 8, 88, 88, 24, fill="#E8F0FF", outline="#E8F0FF")
        canvas.create_text(48, 50, text="查", fill="#2C6BED", font=F(34, True))
        W.label(box, "输入查询条件后点击【查询】", size=12, bold=True,
                bg=C["bg"]).pack(pady=(14, 6))
        W.label(box, "例如身份证号 440301200901011234，或测试号 20230101", size=9,
                color=C["text_mute"], bg=C["bg"]).pack()

    def _show_empty(self, title, desc):
        self._clear_result()
        box = tk.Frame(self.result.inner, bg=C["bg"])
        box.pack(fill="both", expand=True, pady=60)
        W.label(box, title, size=13, bold=True, color=C["text_sub"], bg=C["bg"]).pack()
        W.label(box, desc, size=9, color=C["text_mute"], bg=C["bg"]).pack(pady=(6, 0))

    def _render(self, student):
        self._current = student
        self._clear_result()
        page = tk.Frame(self.result.inner, bg=C["bg"])
        page.pack(fill="both", expand=True)

        scores = db.get_scores_by_test_no(student["test_no"])

        if len(self._students) > 1:
            pick = W.Card(page, padding=12)
            pick.pack(fill="x", pady=(0, 10))
            W.label(pick.body, "找到 %d 名学生，点击切换：" % len(self._students),
                    size=9, color=C["text_mute"]).pack(anchor="w", pady=(0, 6))
            chips = tk.Frame(pick.body, bg=C["card"])
            chips.pack(fill="x")
            for s in self._students[:12]:
                active = s["test_no"] == student["test_no"]
                tk.Button(chips, text="%s %s" % (s["name"], s["class_name"] or ""),
                          font=F(9, active), bd=0, padx=12, pady=6, cursor="hand2",
                          bg=C["primary"] if active else "#EEF2F9",
                          fg="white" if active else C["text_sub"],
                          command=lambda st=s: self._render(st)).pack(side="left", padx=3, pady=2)

        # 学生信息卡
        info_card = tk.Frame(page, bg=C["card"], highlightthickness=1,
                             highlightbackground=C["border"])
        info_card.pack(fill="x")
        tk.Frame(info_card, bg=C["primary"], height=4).pack(fill="x")
        body = tk.Frame(info_card, bg=C["card"])
        body.pack(fill="x", padx=22, pady=18)

        head = tk.Frame(body, bg=C["card"])
        head.pack(fill="x")
        avatar = tk.Canvas(head, width=56, height=56, bg=C["card"], highlightthickness=0)
        avatar.pack(side="left")
        W.rounded_rect(avatar, 1, 1, 55, 55, 16, fill="#E8F0FF", outline="#E8F0FF")
        avatar.create_text(28, 29, text=(student["name"] or "?")[-1], fill=C["primary"],
                           font=F(22, True))

        name_box = tk.Frame(head, bg=C["card"])
        name_box.pack(side="left", padx=14, fill="x", expand=True)
        line1 = tk.Frame(name_box, bg=C["card"])
        line1.pack(anchor="w")
        W.label(line1, student["name"] or "—", size=18, bold=True).pack(side="left")
        if student["gender"]:
            W.label(line1, student["gender"], size=9, color=C["primary"],
                    bg=C["primary_light"], padx=8, pady=2).pack(side="left", padx=8)
        try:
            forced_flag = student["force_flag"]
        except (IndexError, KeyError):
            forced_flag = 0
        if forced_flag:
            W.label(line1, "强行注册", size=9, color=C["warning"], bg="#FFF6E8",
                    padx=8, pady=2).pack(side="left", padx=6)
        W.label(line1, helpers.grade_display(student["grade"]), size=9,
                color=C["success"], bg="#E9F9F0", padx=8, pady=2).pack(side="left")
        W.label(name_box, "测试号 %s    身份证号 %s" %
                (student["test_no"],
                 helpers.mask_id_card(student["id_card"]) if student["id_card"] else "—"),
                size=9, color=C["text_sub"]).pack(anchor="w", pady=(6, 0))

        W.make_button(head, "导出该生汇总", lambda: self._export(student),
                      kind="ghost", size=9, pady=6).pack(side="right")

        meta = tk.Frame(body, bg="#F7F9FD", highlightthickness=1,
                        highlightbackground=C["border"])
        meta.pack(fill="x", pady=(16, 0))
        items = [
            ("学校", student["school"] or "—"),
            ("班级", (student["class_name"] or "—")),
            ("年级", helpers.grade_display(student["grade"])),
            ("出生日期", helpers.birth_from_id_card(student["id_card"]) or "—"),
            ("年龄", (helpers.age_from_id_card(student["id_card"]) + " 岁")
             if helpers.age_from_id_card(student["id_card"]) else "—"),
            ("考试记录", "%d 次" % len(scores)),
        ]
        for i, (k, v) in enumerate(items):
            cell = tk.Frame(meta, bg="#F7F9FD")
            cell.grid(row=i // 3, column=i % 3, sticky="w", padx=18, pady=10)
            W.label(cell, k, size=9, color=C["text_mute"], bg="#F7F9FD").pack(anchor="w")
            W.label(cell, v, size=11, bold=True, bg="#F7F9FD").pack(anchor="w", pady=(2, 0))

        skill = db.get_skill_by_card(student["id_card"] or "")
        if not scores and not skill:
            empty = W.Card(page, padding=26)
            empty.pack(fill="x", pady=12)
            W.label(empty.body, "该学生还没有任何成绩记录", size=12, bold=True,
                    color=C["text_sub"]).pack(anchor="w")
            W.label(empty.body, "可到【成绩导入】按考试日期导入该生的体测成绩。", size=9,
                    color=C["text_mute"]).pack(anchor="w", pady=(6, 0))
            return

        if scores:
            self._render_trend(page, scores)
        self._render_sport_section(page, student, scores)
        self._render_daily(page, student)
        self._render_skill(page, skill)
        self._render_overview(page, student)

    # ---------- 各次体测成绩（三个时期按钮切换，V5.1.0） ----------
    STAGES = ("初一", "初二", "初三")

    def _render_sport_section(self, parent, student, scores):
        by_stage = {}
        for r in scores:
            stage = (r.get("stage_period") or "").replace("时期", "")
            if stage:
                by_stage[stage] = r

        W.SectionHeader(parent, "各次体测成绩",
                        "共 %d 次记录，点击下方按钮切换时期" % len(scores)
                        if scores else "体测成绩",
                        bg=C["bg"]).pack(fill="x", pady=(18, 8))

        bar = tk.Frame(parent, bg=C["bg"])
        bar.pack(fill="x")
        body = tk.Frame(parent, bg=C["bg"])
        body.pack(fill="x", pady=(10, 0))
        buttons = {}

        def show(stage):
            for w in body.winfo_children():
                w.destroy()
            rec = by_stage.get(stage)
            if rec:
                self._render_exam_card(body, rec)
            else:
                card = W.Card(body, padding=18)
                card.pack(fill="x")
                W.label(card.body, "%s时期还没有体测成绩" % stage, size=11, bold=True,
                        color=C["text_sub"], bg=C["card"]).pack(anchor="w")
                W.label(card.body, "可到【体测导入】导入，或在页面下方"
                                   "「成绩一览」里双击补录。", size=9,
                        color=C["text_mute"], bg=C["card"]).pack(anchor="w",
                                                                 pady=(6, 0))
            for st, btn in buttons.items():
                active = (st == stage)
                if active:
                    btn.configure(bg=C["primary"], fg="white", font=F(10, True))
                elif st in by_stage:
                    btn.configure(bg="#EEF2F9", fg=C["text_sub"], font=F(10))
                else:
                    btn.configure(bg="#F7F9FD", fg=C["text_mute"], font=F(10))

        for stage in self.STAGES:
            rec = by_stage.get(stage)
            if rec:
                text = "%s时期 · %s" % (stage,
                                        helpers.fmt_num(rec.get("total_score")) or "—")
            else:
                text = "%s时期 · 无成绩" % stage
            btn = tk.Button(bar, text=text, bd=0, padx=16, pady=7, cursor="hand2",
                            font=F(10), bg="#EEF2F9", fg=C["text_sub"],
                            activebackground=C["primary"], activeforeground="white",
                            command=lambda st=stage: show(st))
            btn.pack(side="left", padx=(0, 8))
            buttons[stage] = btn

        if by_stage:
            default = "初三" if "初三" in by_stage else sorted(by_stage)[-1]
        else:
            default = "初一"
        show(default)

    # ---------- 成绩一览（V5.0.0） ----------
    OVERVIEW_COLUMNS = [
        ("item", "项目", 190, "w"),
        ("date", "考试时间", 110, "center"),
        ("score", "成绩", 110, "center"),
        ("level", "总分评价", 100, "center"),
        ("exempt", "免考", 100, "center"),
        ("remark", "备注", 220, "w"),
    ]

    def _overview_rows(self, student):
        """把 3 次体测 + 5 次日常 + 1 次专项拼成 9 行，没有的就是空记录。"""
        sport = {}
        for r in db.get_scores_by_test_no(student["test_no"]):
            stage = (r.get("stage_period") or "").replace("时期", "")
            if stage:
                sport[stage] = r
        card = helpers.normalize_id_card(student["id_card"] or "")
        daily = {}
        if card:
            for r in db.fetch_daily_by_card(card):
                daily[r.get("stage_sem") or ""] = r
        skill = db.get_skill_by_card(card) if card else None

        rows = []
        for stage in ("初一", "初二", "初三"):
            rec = sport.get(stage) or {}
            rows.append({"kind": "sport", "stage": stage, "semester": "",
                         "key": "sport:" + stage, "label": "%s时期体测" % stage,
                         "record": rec or None,
                         "date": helpers.record_label(rec) if rec else "",
                         "score": rec.get("total_score") or "",
                         "level": rec.get("total_level") or "",
                         "exempt": rec.get("exempt") or "",
                         "remark": rec.get("remark") or ""})
        for stage, sem in (("初一", "上学期"), ("初一", "下学期"),
                           ("初二", "上学期"), ("初二", "下学期"),
                           ("初三", "上学期")):
            term = stage + sem
            rec = daily.get(term) or {}
            rows.append({"kind": "daily", "stage": stage, "semester": sem,
                         "key": "daily:" + term, "label": term + "日常考核",
                         "record": rec or None,
                         "date": helpers.record_label(rec) if rec else "",
                         "score": rec.get("score") or "",
                         "level": "", "exempt": "",
                         "remark": rec.get("remark") or ""})
        rec = skill or {}
        rows.append({"kind": "skill", "stage": "初三", "semester": "下学期",
                     "key": "skill", "label": "专项技能体测", "record": skill,
                     "date": helpers.record_label(rec) if rec else "",
                     "score": rec.get("score") or "",
                     "level": "", "exempt": rec.get("exempt") or "",
                     "remark": ""})
        return rows

    def _render_overview(self, parent, student):
        rows = self._overview_rows(student)
        missing = sum(1 for r in rows if not r["record"])
        W.SectionHeader(parent, "成绩一览",
                        "共 %d 项，其中 %d 项暂无成绩；双击任意一行可新增或修改"
                        % (len(rows), missing),
                        bg=C["bg"]).pack(fill="x", pady=(18, 10))
        card = W.Card(parent, padding=10)
        card.pack(fill="x")
        self._overview = {r["key"]: r for r in rows}
        self._overview_table = W.DataTable(
            card.body, self.OVERVIEW_COLUMNS, height=len(rows) + 1,
            on_double=self._edit_overview_row, sortable=False)
        self._overview_table.pack(fill="both", expand=True)
        data = []
        for r in rows:
            data.append((r["key"], [
                r["label"], r["date"] or "", r["score"], r["level"],
                r["exempt"], r["remark"]]))
        self._overview_table.set_rows(
            data, empty_text="暂无成绩项目（双击可新增）")
        W.label(card.body, "提示：空白表示该项还没有导入或没有考试；双击行即可录入或修改"
                          "（需要二次密码）。",
                size=9, color=C["text_mute"], bg=C["card"]).pack(anchor="w", pady=(8, 0))

    def _edit_overview_row(self, iid):
        info = getattr(self, "_overview", {}).get(iid)
        if not info or not getattr(self, "_current", None):
            return
        from ui.record_edit import DailyRecordDialog, SkillRecordDialog, SportRecordDialog
        student = self._current
        kwargs = dict(student=student, stage=info["stage"], record=info["record"],
                      semester=info["semester"], label=info["label"],
                      on_saved=lambda: self._render(student))
        if info["kind"] == "sport":
            SportRecordDialog(self, **kwargs)
        elif info["kind"] == "daily":
            DailyRecordDialog(self, **kwargs)
        else:
            SkillRecordDialog(self, **kwargs)

    def _render_trend(self, parent, scores):
        values = []
        for r in scores:
            v = helpers.safe_float(r["total_score"])
            values.append((r.get("exam_label") or helpers.format_exam_date(r["exam_date"]), v))
        if not any(v is not None for _, v in values):
            return
        card = W.Card(parent, padding=18)
        card.pack(fill="x", pady=(12, 0))
        W.label(card.body, "总得分走势", size=12, bold=True).pack(anchor="w")
        canvas = tk.Canvas(card.body, height=40 + len(values) * 32, bg=C["card"],
                           highlightthickness=0)
        canvas.pack(fill="x", pady=(10, 0))

        def draw(_event=None):
            canvas.delete("all")
            w = canvas.winfo_width()
            if w < 50:
                return
            left, right = 92, w - 20
            max_v = max([v for _, v in values if v is not None] + [100])
            for i, (year, v) in enumerate(values):
                y = 26 + i * 32
                canvas.create_text(left - 10, y, text=year, anchor="e",
                                   fill=C["text_sub"], font=F(9))
                canvas.create_rectangle(left, y - 8, right, y + 8, fill="#EEF2F9", outline="")
                if v is not None:
                    width = (right - left) * min(v / max_v, 1.0)
                    canvas.create_rectangle(left, y - 8, left + max(width, 2), y + 8,
                                            fill=C["primary"], outline="")
                    canvas.create_text(left + width + 8, y, text=helpers.fmt_num(v),
                                       anchor="w", fill=C["text"], font=F(9, True))
                else:
                    canvas.create_text(left + 8, y, text="无成绩", anchor="w",
                                       fill=C["text_mute"], font=F(9))

        canvas.bind("<Configure>", draw)
        canvas.after(60, draw)

    def _render_daily(self, parent, student):
        """日常参与情况考核成绩（按身份证号匹配）"""
        card_id = helpers.normalize_id_card(student["id_card"]) if student["id_card"] else ""
        records = db.fetch_daily_by_card(card_id) if card_id else []
        head = W.SectionHeader(parent, "日常考核成绩",
                              "共 %d 条记录（按成绩上传时间倒序）" % len(records) if records
                              else "日常参与情况考核成绩", bg=C["bg"])
        head.pack(fill="x", pady=(18, 10))

        if not records:
            box = W.Card(parent, padding=16)
            box.pack(fill="x")
            msg = ("该学生还没有日常考核成绩，可到【日常考核】选择成绩上传时间后导入。"
                   if card_id else
                   "该学生未登记身份证号，日常考核按身份证号匹配，请先到【学生管理】补填身份证号。")
            W.label(box.body, msg, size=9, color=C["text_mute"]).pack(anchor="w")
            return

        table_card = tk.Frame(parent, bg=C["card"], highlightthickness=1,
                              highlightbackground=C["border"])
        table_card.pack(fill="x")
        # 表头与数据用同一套列宽与对齐方式，避免列名与数据错位
        headers = ["成绩上传时间", "年级学期", "成绩", "备注"]
        widths = [18, 16, 10, 32]
        anchors = ["w", "w", "center", "w"]
        for c, (text, w, anchor) in enumerate(zip(headers, widths, anchors)):
            cell = tk.Frame(table_card, bg="#EEF3FC")
            cell.grid(row=0, column=c, sticky="nsew")
            tk.Label(cell, text=text, font=F(9, True), bg="#EEF3FC",
                     fg=C["text_sub"], anchor=anchor).pack(fill="x", padx=12, pady=8)
            table_card.columnconfigure(c, weight=w, uniform="d")

        for i, r in enumerate(records):
            bg = C["row_alt"] if i % 2 else C["card"]
            values = [r.get("exam_label") or helpers.format_exam_date(r["exam_date"]),
                      r.get("stage_sem") or "—",
                      helpers.fmt_num(r.get("score")) or r.get("score") or "—",
                      r.get("remark") or "—"]
            for c, val in enumerate(values):
                cell = tk.Frame(table_card, bg=bg)
                cell.grid(row=i + 1, column=c, sticky="nsew")
                color = C["primary"] if c == 2 else C["text"]
                font = F(11, True) if c == 2 else F(10)
                tk.Label(cell, text=val, font=font, bg=bg, fg=color, anchor=anchors[c],
                         justify="left" if c != 2 else "center",
                         wraplength=0 if c == 2 else 260).pack(
                    fill="x", padx=12, pady=7)

    def _render_skill(self, parent, record):
        """专项技能体测（每人一条，初三下学期）"""
        W.SectionHeader(parent, "专项技能体测",
                        "初中阶段一次，初三下学期考试", bg=C["bg"]).pack(
            fill="x", pady=(18, 10))
        card = W.Card(parent, padding=18)
        card.pack(fill="x")
        body = card.body
        if not record:
            W.label(body, "还没有专项技能体测成绩", size=11, bold=True,
                    color=C["text_sub"]).pack(anchor="w")
            W.label(body, "可到【专项技能】页面导入或录入。", size=9,
                    color=C["text_mute"]).pack(anchor="w", pady=(6, 0))
            return

        head = tk.Frame(body, bg=C["card"])
        head.pack(fill="x")
        W.label(head, record.get("exam_label") or "专项技能体测", size=14,
                bold=True).pack(side="left")
        W.label(head, "初三下学期", size=9, color=C["primary"], bg=C["primary_light"],
                padx=8, pady=2).pack(side="left", padx=10)
        if record.get("exempt"):
            W.label(head, "免考：%s" % record["exempt"], size=9, color=C["warning"],
                    bg="#FFF6E8", padx=8, pady=2).pack(side="left", padx=8)

        right = tk.Frame(head, bg=C["card"])
        right.pack(side="right")
        W.label(right, "专项技能得分", size=10, color=C["text_mute"]).pack(
            side="left", padx=(0, 6))
        W.label(right, helpers.fmt_num(record.get("score")) or "—", size=22, bold=True,
                color=C["primary"]).pack(side="left")

    def _render_exam_card(self, parent, row):
        card = tk.Frame(parent, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["border"])
        card.pack(fill="x", pady=6)

        head = tk.Frame(card, bg=C["card"])
        head.pack(fill="x", padx=20, pady=(16, 0))
        W.label(head, helpers.record_label(row), size=14, bold=True).pack(side="left")
        if row.get("stage_period"):
            W.label(head, row["stage_period"], size=9, color=C["primary"],
                    bg=C["primary_light"], padx=8, pady=2).pack(side="left", padx=10)
        if row.get("exempt"):
            W.label(head, "免考：%s" % row["exempt"], size=9, color=C["warning"],
                    bg="#FFF6E8", padx=8, pady=2).pack(side="left", padx=8)

        right = tk.Frame(head, bg=C["card"])
        right.pack(side="right")
        W.label(right, "总得分", size=10, color=C["text_mute"]).pack(side="left", padx=(0, 6))
        W.label(right, helpers.fmt_num(row["total_score"]) or "—", size=22, bold=True,
                color=C["primary"]).pack(side="left")
        W.label(right, "总分评价", size=10, color=C["text_mute"]).pack(side="left",
                                                                     padx=(18, 6))
        W.label(right, row.get("total_level") or row.get("level_band") or "—", size=22,
                bold=True, color=C["text"]).pack(side="left")
        if row.get("total_level") and row.get("level_band") \
                and row["total_level"] != row["level_band"]:
            # 文件里的评价与按总分算出的等级不一致时，标注提示
            fill, fg = config.LEVEL_TONES.get(row["level_band"], ("#EEF2F8", C["text_sub"]))
            W.label(right, "按总分：" + row["level_band"], size=9, color=fg, bg=fill,
                    padx=8, pady=3).pack(side="left", padx=10)

        W.hline(card, color=C["border"])

        if row.get("remark"):
            W.label(card, "备注：%s" % row["remark"], size=9, color=C["text_sub"],
                    bg=C["card"], wraplength=860,
                    justify="left").pack(anchor="w", padx=20, pady=(8, 0))

        grid = tk.Frame(card, bg=C["card"])
        grid.pack(fill="x", padx=20, pady=14)
        for i in range(3):
            grid.columnconfigure(i, weight=1, uniform="item")

        cells = [("身高", row["height"], "cm", ""), ("体重", row["weight"], "kg", "")]
        for raw_col, score_col, label in DETAIL_ITEMS:
            cells.append((label, row[raw_col], "", row[score_col]))
        if (self._current["gender"] or "") == "女":
            cells.append(("仰卧起坐", row["sit_up"], "个", row["sit_up_score"]))
            cells.append(("800米跑", row["run_800m"], "", row["run_800m_score"]))
        else:
            cells.append(("引体向上", row["pull_up"], "个", row["pull_up_score"]))
            cells.append(("1000米跑", row["run_1000m"], "", row["run_1000m_score"]))

        for i, (label_text, value, unit, score) in enumerate(cells):
            cell = tk.Frame(grid, bg="#F7F9FD", highlightthickness=1,
                            highlightbackground="#EDF1F8")
            cell.grid(row=i // 3, column=i % 3, sticky="nsew", padx=5, pady=5)
            inner = tk.Frame(cell, bg="#F7F9FD")
            inner.pack(fill="x", padx=12, pady=10)
            top = tk.Frame(inner, bg="#F7F9FD")
            top.pack(fill="x")
            W.label(top, label_text, size=9, color=C["text_mute"], bg="#F7F9FD").pack(side="left")
            if score:
                score_f = helpers.safe_float(score) or 0
                fill = "#0FA958" if score_f >= 80 else ("#E58A0B" if score_f >= 60 else "#E5484D")
                tk.Label(top, text="得分 %s" % helpers.fmt_num(score), font=F(9, True),
                         bg=fill, fg="white", padx=6, pady=1).pack(side="right")
            vrow = tk.Frame(inner, bg="#F7F9FD")
            vrow.pack(anchor="w", pady=(4, 0))
            W.label(vrow, helpers.fmt_num(value) or "—", size=16, bold=True,
                    bg="#F7F9FD").pack(side="left")
            if unit:
                W.label(vrow, unit, size=8, color=C["text_mute"],
                        bg="#F7F9FD").pack(side="left", padx=3, pady=(5, 0))

    def _export(self, student):
        path = filedialog.asksaveasfilename(
            parent=self, title="导出学生成绩汇总", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="%s_%s_成绩汇总.xlsx" % (student["name"], student["test_no"]),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        try:
            exporter.export_student_summary(path, keyword=student["test_no"])
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc), parent=self)
            return
        W.toast(self, "汇总表已导出")
        helpers.open_in_explorer(path)
