# -*- coding: utf-8 -*-
"""
ui/home.py —— 首页工作台
------------------------------------------------------------------
上方统计卡（学生数/成绩数/学年/学校），下方功能入口卡片，
底部提示最近备份与使用引导。整体卡片式布局、统一配色。
"""
import datetime
import tkinter as tk

import config
import db
from ui import widgets as W
from utils import helpers

C = config.COLORS
F = config.font


class HomePage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.scroll = W.ScrollFrame(self, bg=C["bg"])
        self.scroll.pack(fill="both", expand=True)
        self.inner = self.scroll.inner
        self._build()

    # ---------- 构建 ----------
    def _build(self):
        wrap = tk.Frame(self.inner, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=26, pady=20)

        # 顶部问候
        head = tk.Frame(wrap, bg=C["bg"])
        head.pack(fill="x")
        left = tk.Frame(head, bg=C["bg"])
        left.pack(side="left", anchor="w")
        W.label(left, "工作台", size=22, bold=True, bg=C["bg"]).pack(anchor="w")
        today = datetime.date.today()
        week = "一二三四五六日"[today.weekday()]
        W.label(left, "%d 年 %d 月 %d 日  星期%s" % (today.year, today.month, today.day, week),
                size=10, color=C["text_mute"], bg=C["bg"]).pack(anchor="w", pady=(4, 0))

        right = tk.Frame(head, bg=C["bg"])
        right.pack(side="right", anchor="e")
        W.make_button(right, "立即备份", lambda: self.app.quick_backup(),
                      kind="ghost", size=10, pady=7).pack(side="right", padx=6)
        W.make_button(right, "刷新数据", self.refresh, kind="secondary",
                      size=10, pady=7).pack(side="right", padx=6)

        # 统计卡片
        self.stat_row = tk.Frame(wrap, bg=C["bg"])
        self.stat_row.pack(fill="x", pady=(18, 6))
        for i in range(4):
            self.stat_row.columnconfigure(i, weight=1, uniform="stat")

        # 功能入口
        tk.Frame(wrap, bg=C["bg"], height=8).pack(fill="x")
        W.SectionHeader(wrap, "常用功能", "点击卡片进入对应功能模块",
                        bg=C["bg"]).pack(fill="x", pady=(8, 12))

        self.grid_frame = tk.Frame(wrap, bg=C["bg"])
        self.grid_frame.pack(fill="both", expand=True)
        for i in range(4):
            self.grid_frame.columnconfigure(i, weight=1, uniform="entry")

        entries = [
            ("students", "生", "blue", "学生管理", "导入/新增/修改学生名单", "students"),
            ("import", "成", "green", "体测导入", "按考试日期批量导入", "scores_import"),
            ("maintain", "改", "teal", "体测维护", "筛选核对，改分需密码", "scores_maintain"),
            ("daily", "日", "purple", "日常考核", "日常参与情况考核成绩", "daily"),
            ("query", "查", "orange", "成绩查询", "身份证/测试号/姓名查询", "query"),
            ("stats", "统", "purple", "统计分析", "平均分、等级率、趋势", "stats"),
            ("reports", "报", "blue", "报表导出", "标准 Excel 报表与模板", "reports"),
            ("backup", "备", "teal", "备份恢复", "一键备份 / 恢复数据", "settings"),
        ]
        for idx, (_, char, tone, title, desc, page) in enumerate(entries):
            card = self._entry_card(self.grid_frame, char, tone, title, desc, page)
            card.grid(row=idx // 4, column=idx % 4, sticky="nsew", padx=6, pady=6)

        # 底部提示
        self.foot = W.Card(wrap, padding=16)
        self.foot.pack(fill="x", pady=(18, 6))
        W.label(self.foot.body, "使用提示", size=11, bold=True).pack(anchor="w")
        tips = [
            "1. 先用【学生管理】导入学生名单（测试号唯一、年级填「2023级」），再按考试日期导入成绩。",
            "2. 导入前建议用【报表导出 → 导入模板】生成标准模板，避免表头不识别。",
            "3. 数据存于 data 目录（data.db），每次启动自动备份到 data\\backup，可在【系统设置】恢复。",
            "4. 某次考试的时期（初一时期等）由「年级 + 考试日期」自动推算，超出初中三年会拦截。",
        ]
        for t in tips:
            W.label(self.foot.body, t, size=9, color=C["text_sub"]).pack(anchor="w", pady=2)

        self.refresh()

    def _entry_card(self, parent, char, tone, title, desc, page):
        card = tk.Frame(parent, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["border"], cursor="hand2")
        body = tk.Frame(card, bg=C["card"])
        body.pack(fill="both", expand=True, padx=16, pady=16)

        top = tk.Frame(body, bg=C["card"])
        top.pack(fill="x")
        badge = W.icon_badge(top, char, tone, size=42, bg=C["card"])
        badge.pack(side="left")

        arrow = W.label(top, "›", size=16, color=C["text_mute"], bg=C["card"])
        arrow.pack(side="right", pady=(2, 0))

        texts = tk.Frame(top, bg=C["card"])
        texts.pack(side="left", padx=(12, 0), fill="x", expand=True)
        W.label(texts, title, size=12, bold=True, bg=C["card"]).pack(anchor="w")
        W.label(texts, desc, size=9, color=C["text_mute"], bg=C["card"]).pack(anchor="w",
                                                                              pady=(3, 0))

        def enter(_e=None):
            card.configure(highlightbackground=C["primary"], highlightthickness=2)
            arrow.configure(fg=C["primary"])
            body.configure(bg="#FBFDFF")

        def leave(_e=None):
            card.configure(highlightbackground=C["border"], highlightthickness=1)
            arrow.configure(fg=C["text_mute"])
            body.configure(bg=C["card"])

        def click(_e=None):
            self.app.show_page("settings" if page == "backup" else page)

        for w in (card, body, top, texts, badge, arrow):
            w.bind("<Enter>", enter)
            w.bind("<Leave>", leave)
            w.bind("<Button-1>", click)
        return card

    # ---------- 数据刷新 ----------
    def refresh(self):
        info = db.summary()
        for child in self.stat_row.winfo_children():
            child.destroy()
        recent = [helpers.format_exam_date(d) for d in info["years"][-2:]]
        stats = [
            ("学生总数", "%d" % info["students"], "人", "blue", "已建档学生"),
            ("成绩记录", "%d" % info["scores"], "条", "green", "体测成绩累计"),
            ("日常考核", "%d" % info.get("daily", 0), "条", "teal", "日常参与情况考核"),
            ("考试次数", "%d" % len(info["years"]), "次", "orange",
             "、".join(recent) if recent else "尚未导入成绩"),
        ]
        for i, (title, value, unit, tone, sub) in enumerate(stats):
            card = self._stat_card(self.stat_row, title, value, unit, tone, sub)
            card.grid(row=0, column=i, sticky="nsew", padx=6)

        # 最近备份
        for child in self.foot.body.winfo_children():
            if getattr(child, "is_backup_row", False):
                child.destroy()
        row = tk.Frame(self.foot.body, bg=C["card"])
        row.is_backup_row = True
        row.pack(fill="x", pady=(8, 0))
        W.label(row, "最近备份：%s" % db.last_backup_time(), size=9,
                color=C["text_mute"]).pack(side="left")
        W.label(row, "数据文件：%s" % config.DB_PATH, size=9,
                color=C["text_mute"]).pack(side="right")

    def _stat_card(self, parent, title, value, unit, tone, sub):
        fill, fg = config.CARD_TONES.get(tone, config.CARD_TONES["blue"])
        card = tk.Frame(parent, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["border"])
        body = tk.Frame(card, bg=C["card"])
        body.pack(fill="both", expand=True, padx=18, pady=16)

        top = tk.Frame(body, bg=C["card"])
        top.pack(fill="x")
        tk.Frame(top, bg=fg, width=22, height=4).pack(side="left")
        W.label(top, title, size=10, color=C["text_sub"], bg=C["card"]).pack(
            side="left", padx=(8, 0))

        num_row = tk.Frame(body, bg=C["card"])
        num_row.pack(fill="x", pady=(10, 0))
        W.label(num_row, value, size=26, bold=True, bg=C["card"]).pack(side="left")
        if unit:
            W.label(num_row, unit, size=10, color=C["text_mute"], bg=C["card"]).pack(
                side="left", padx=(6, 0), pady=(8, 0))
        W.label(body, sub, size=9, color=C["text_mute"], bg=C["card"]).pack(
            anchor="w", pady=(6, 0))
        return card
