# -*- coding: utf-8 -*-
"""
ui/stats.py —— 统计分析（V1.5.0）
------------------------------------------------------------------
按 学校 / 年级 / 考试日期 筛选，展示：
  * 关键指标卡（参测人数、平均总分、最高分、最低分）
  * 成绩等级率：优秀率 / 良好率 / 及格率 / 不及格率（90、80、60 分界）+ 环形图
  * 各项目平均分柱状图、各次考试平均总分趋势图
  * 项目统计明细表 + 一键导出 Excel（含等级率页）
"""
import tkinter as tk
from tkinter import messagebox, filedialog

import config
import db
from ui import widgets as W
from utils import exporter, helpers

C = config.COLORS
F = config.font


class StatsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._rows = []
        self._figs = []
        self._rate_figs = []
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _build(self):
        self.scroll = W.ScrollFrame(self, bg=C["bg"])
        self.scroll.pack(fill="both", expand=True)
        wrap = tk.Frame(self.scroll.inner, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        head = tk.Frame(wrap, bg=C["bg"])
        head.pack(fill="x")
        W.SectionHeader(head, "统计分析", "项目平均分、等级率与考试趋势，支持按范围筛选",
                        bg=C["bg"]).pack(side="left", anchor="w")
        W.make_button(head, "导出统计表", self._export, kind="ghost", size=10,
                      pady=7).pack(side="right")

        bar = W.Card(wrap, padding=12)
        bar.pack(fill="x", pady=(14, 10))
        row = tk.Frame(bar.body, bg=C["card"])
        row.pack(fill="x")
        self.school_var = tk.StringVar(value="全部学校")
        self.grade_var = tk.StringVar(value="全部年级")
        self.exam_var = tk.StringVar(value="全部考试")

        W.label(row, "学校", size=10, color=C["text_sub"]).pack(side="left", padx=(6, 6))
        self.school_combo = W.make_combo(row, ["全部学校"], self.school_var, width=16)
        self.school_combo.pack(side="left")
        self.school_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        W.label(row, "年级", size=10, color=C["text_sub"]).pack(side="left", padx=(14, 6))
        self.grade_combo = W.make_combo(row, ["全部年级"], self.grade_var, width=10)
        self.grade_combo.pack(side="left")
        self.grade_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        W.label(row, "考试日期", size=10, color=C["text_sub"]).pack(side="left", padx=(14, 6))
        self.exam_combo = W.make_combo(row, ["全部考试"], self.exam_var, width=13)
        self.exam_combo.pack(side="left")
        self.exam_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        W.make_button(row, "刷新", self.refresh, kind="secondary", size=10,
                      pady=5).pack(side="left", padx=12)

        # 指标卡
        self.kpi_row = tk.Frame(wrap, bg=C["bg"])
        self.kpi_row.pack(fill="x")
        for i in range(4):
            self.kpi_row.columnconfigure(i, weight=1, uniform="kpi")

        # 等级分析
        self.rate_card = W.Card(wrap, padding=16)
        self.rate_card.pack(fill="x", pady=(4, 8))
        self.rate_body = tk.Frame(self.rate_card.body, bg=C["card"])
        self.rate_body.pack(fill="both", expand=True)

        # 图表
        charts = tk.Frame(wrap, bg=C["bg"], height=286)
        charts.pack(fill="x", pady=(0, 6))
        charts.pack_propagate(False)
        charts.grid_propagate(False)
        charts.columnconfigure(0, weight=3, uniform="ch")
        charts.columnconfigure(1, weight=2, uniform="ch")
        charts.rowconfigure(0, weight=1)

        self.bar_card = tk.Frame(charts, bg=C["card"], highlightthickness=1,
                                 highlightbackground=C["border"])
        self.bar_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.trend_card = tk.Frame(charts, bg=C["card"], highlightthickness=1,
                                   highlightbackground=C["border"])
        self.trend_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        # 明细表
        tbl_card = W.Card(wrap, padding=12)
        tbl_card.pack(fill="x", pady=(4, 10))
        W.label(tbl_card.body, "各项目统计明细", size=11, bold=True).pack(anchor="w", padx=4,
                                                                        pady=(0, 6))
        self.table = W.DataTable(tbl_card.body, [
            ("item", "项目", 150, "w"),
            ("count", "有效人数", 90, "center"),
            ("avg", "平均分", 90, "center"),
            ("max", "最高分", 90, "center"),
            ("min", "最低分", 90, "center"),
        ], height=5)
        self.table.pack(fill="x")

    # ---------- 数据 ----------
    def _filters(self):
        return (
            "" if self.school_var.get() in ("", "全部学校") else self.school_var.get(),
            "" if self.grade_var.get() in ("", "全部年级") else self.grade_var.get(),
            self._date_map.get(self.exam_var.get(), ""),
        )

    def refresh(self):
        dates = [helpers.format_exam_date(d) for d in db.list_exam_dates()]
        self._date_map = {"全部考试": ""}
        for d in db.list_exam_dates():
            self._date_map[helpers.format_exam_date(d)] = d
        self.exam_combo.configure(values=["全部考试"] + dates)
        schools = ["全部学校"] + db.distinct_values("school")
        grades = ["全部年级"] + db.distinct_values("grade")
        self.school_combo.configure(values=schools)
        self.grade_combo.configure(values=grades)
        if self.exam_var.get() not in ["全部考试"] + dates:
            self.exam_var.set("全部考试")
        if self.school_var.get() not in schools:
            self.school_var.set("全部学校")
        if self.grade_var.get() not in grades:
            self.grade_var.set("全部年级")

        school, grade, year = self._filters()
        self._rows = db.fetch_scores_joined(school=school, grade=grade, exam_date=year)
        self._render_kpi()
        self._render_rate()
        self._render_table()
        self._render_charts()

    def _render_kpi(self):
        for child in self.kpi_row.winfo_children():
            child.destroy()
        totals = [helpers.safe_float(r["total_score"]) for r in self._rows]
        valid = [v for v in totals if v is not None]
        skipped = len(totals) - len(valid)
        totals = valid
        avg = sum(totals) / len(totals) if totals else None
        sub_people = "条有总得分的记录" + ("，另 %d 条空分未计入" % skipped if skipped else "")
        kpis = [
            ("参测人数", "%d" % len(valid), sub_people, "blue"),
            ("平均总分", helpers.fmt_avg(avg), "总得分均值", "green"),
            ("最高总分", helpers.fmt_num(max(totals)) if totals else "—", "总得分最高", "orange"),
            ("最低总分", helpers.fmt_num(min(totals)) if totals else "—", "总得分最低", "purple"),
        ]
        for i, (title, value, sub, tone) in enumerate(kpis):
            fill, fg = config.CARD_TONES.get(tone, config.CARD_TONES["blue"])
            card = tk.Frame(self.kpi_row, bg=C["card"], highlightthickness=1,
                            highlightbackground=C["border"])
            card.grid(row=0, column=i, sticky="nsew", padx=6, pady=(2, 8))
            inner = tk.Frame(card, bg=C["card"])
            inner.pack(fill="both", expand=True, padx=16, pady=10)
            tk.Frame(inner, bg=fg, width=20, height=3).pack(anchor="w")
            W.label(inner, title, size=9, color=C["text_sub"]).pack(anchor="w", pady=(6, 0))
            W.label(inner, value, size=20, bold=True).pack(anchor="w")
            W.label(inner, sub, size=8, color=C["text_mute"]).pack(anchor="w")

    # ---------- 等级率 ----------
    def _render_rate(self):
        for fig in self._rate_figs:
            try:
                fig.clear()
            except Exception:
                pass
        self._rate_figs = []
        for child in self.rate_body.winfo_children():
            child.destroy()
        totals = [helpers.safe_float(r["total_score"]) for r in self._rows]
        totals = [v for v in totals if v is not None]
        rs = helpers.rate_stats(totals)

        title_row = tk.Frame(self.rate_body, bg=C["card"])
        title_row.pack(fill="x")
        W.label(title_row, "成绩等级分析", size=12, bold=True).pack(side="left")
        W.label(title_row, "优秀 ≥90　良好 80~89.9　及格 60~79.9　不及格 <60", size=9,
                color=C["text_mute"]).pack(side="left", padx=12)
        W.label(title_row, "（优良率 = 优秀率 + 良好率；合格率 = 100% − 不及格率；"
                           "总得分为空不计入）", size=9,
                color=C["text_mute"]).pack(side="left")

        content = tk.Frame(self.rate_body, bg=C["card"])
        content.pack(fill="x", pady=(10, 0))

        left = tk.Frame(content, bg=C["card"])
        left.pack(side="left", fill="both", expand=True)
        for i in range(3):
            left.columnconfigure(i, weight=1, uniform="rate")

        cards = [
            ("优秀率", rs["rates"]["优秀"], rs["counts"]["优秀"], "优秀", "#0FA958", "#E4F7EF"),
            ("良好率", rs["rates"]["良好"], rs["counts"]["良好"], "良好", "#2C6BED", "#E8F0FF"),
            ("及格率", rs["rates"]["及格"], rs["counts"]["及格"], "及格", "#E58A0B", "#FFF3E0"),
            ("不及格率", rs["rates"]["不及格"], rs["counts"]["不及格"], "不及格",
             "#E5484D", "#FFEAEA"),
            ("优良率", rs["extra"]["优良率"], rs["extra_counts"]["优良"],
             "优秀+良好", "#0F9B9B", "#E2F7F7"),
            ("合格率", rs["extra"]["合格率"], rs["extra_counts"]["合格"],
             "非不及格", "#7A5AF8", "#F0E9FF"),
        ]
        for idx, (title, rate, count, sub, fg, fill) in enumerate(cards):
            box = tk.Frame(left, bg=fill, highlightthickness=0)
            box.grid(row=idx // 3, column=idx % 3, sticky="nsew", padx=5, pady=5)
            inner = tk.Frame(box, bg=fill)
            inner.pack(fill="both", expand=True, padx=14, pady=10)
            row = tk.Frame(inner, bg=fill)
            row.pack(fill="x")
            W.label(row, title, size=10, color=fg, bg=fill).pack(side="left")
            W.label(row, "%d 人" % count, size=9, color=fg, bg=fill).pack(side="right")
            W.label(inner, "%.1f%%" % rate, size=22, bold=True,
                    color=fg, bg=fill).pack(anchor="w")
            W.label(inner, sub, size=8, color=fg, bg=fill).pack(anchor="w")

        # 环形图
        chart_box = tk.Frame(content, bg=C["card"], width=200)
        chart_box.pack(side="right", fill="y", padx=(10, 0))
        chart_box.pack_propagate(False)
        self._render_pie(chart_box, rs)

    def _render_pie(self, parent, rs):
        try:
            import matplotlib
            matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei",
                                                      "DejaVu Sans"]
            matplotlib.rcParams["axes.unicode_minus"] = False
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        except ImportError:
            W.label(parent, "未安装 matplotlib", size=9, color=C["text_mute"],
                    bg=C["card"]).pack(expand=True)
            return
        if not rs["total"]:
            W.label(parent, "暂无可统计的数据", size=9, color=C["text_mute"],
                    bg=C["card"]).pack(expand=True)
            return
        fig = Figure(figsize=(1.95, 1.35), dpi=100, facecolor=C["card"])
        ax = fig.add_subplot(111)
        values = [rs["counts"][k] for k in config.RATE_LEVELS]
        colors = ["#0FA958", "#2C6BED", "#E58A0B", "#E5484D"]
        keep = [(v, c, k) for v, c, k in zip(values, colors, config.RATE_LEVELS) if v > 0]
        if not keep:
            W.label(parent, "暂无可统计的数据", size=9, color=C["text_mute"],
                    bg=C["card"]).pack(expand=True)
            return
        ax.pie([k[0] for k in keep], colors=[k[1] for k in keep],
               startangle=90, counterclock=False,
               wedgeprops={"width": 0.38, "edgecolor": "white", "linewidth": 2})
        ax.text(0, 0, "%d\n人次" % rs["total"], ha="center", va="center", fontsize=9,
                color=C["text_sub"])
        ax.set_aspect("equal")
        fig.tight_layout(pad=0.1)
        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.draw()
        widget = canvas.get_tk_widget()
        widget.configure(bg=C["card"], highlightthickness=0, bd=0)
        widget.pack(fill="both", expand=True)
        self._rate_figs.append(fig)

    def _render_table(self):
        stats = exporter.compute_item_stats(self._rows)
        data = [[s["item"], s["count"], helpers.fmt_avg(s["avg"]),
                 helpers.fmt_num(s["max"]) if s["max"] is not None else "—",
                 helpers.fmt_num(s["min"]) if s["min"] is not None else "—"] for s in stats]
        self.table.set_rows(data, empty_text="当前范围内没有成绩数据")

    # ---------- 图表 ----------
    def _render_charts(self):
        try:
            import matplotlib
        except ImportError:
            for card in (self.bar_card, self.trend_card):
                for c in card.winfo_children():
                    c.destroy()
                tk.Label(card, text="未安装 matplotlib，无法显示图表。", font=F(10),
                         bg=C["card"], fg=C["text_mute"]).pack(expand=True)
            return

        matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei",
                                                  "Microsoft YaHei UI", "DejaVu Sans"]
        matplotlib.rcParams["axes.unicode_minus"] = False
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        for card in (self.bar_card, self.trend_card):
            for c in card.winfo_children():
                c.destroy()
        for fig in self._figs:
            try:
                fig.clear()
            except Exception:
                pass
        self._figs = []

        # 柱状图：各项目平均分
        stats = [s for s in exporter.compute_item_stats(self._rows) if s["avg"] is not None]
        bar_box = tk.Frame(self.bar_card, bg=C["card"])
        bar_box.pack(fill="both", expand=True, padx=10, pady=10)
        W.label(bar_box, "各项目平均分", size=11, bold=True,
                bg=C["card"]).pack(anchor="w", padx=6, pady=(4, 0))

        if stats:
            fig = Figure(figsize=(4.6, 2.6), dpi=100, facecolor=C["card"])
            ax = fig.add_subplot(111)
            labels = [s["item"] for s in stats]
            values = [round(s["avg"], 2) for s in stats]
            bars = ax.bar(range(len(values)), values, color="#3E7BF7", width=0.62)
            ax.set_facecolor(C["card"])
            ax.set_xticks(range(len(labels)))
            ax.set_xticklabels(labels, rotation=28, ha="right", fontsize=8,
                               color=C["text_sub"])
            ax.tick_params(axis="y", labelsize=8, colors=C["text_mute"])
            ax.set_ylim(0, max(values + [100]) * 1.15)
            for spine in ("top", "right"):
                ax.spines[spine].set_visible(False)
            ax.spines["left"].set_color("#DDE5F0")
            ax.spines["bottom"].set_color("#DDE5F0")
            ax.grid(axis="y", color="#EEF2F9", linewidth=0.8)
            ax.set_axisbelow(True)
            for b, v in zip(bars, values):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.2, "%.1f" % v,
                        ha="center", va="bottom", fontsize=7.5, color=C["text"])
            fig.tight_layout(pad=0.6)
            canvas = FigureCanvasTkAgg(fig, master=bar_box)
            canvas.draw()
            widget = canvas.get_tk_widget()
            widget.configure(bg=C["card"], highlightthickness=0, bd=0)
            widget.pack(fill="both", expand=True)
            self._figs.append(fig)
        else:
            W.label(bar_box, "暂无可统计的数据", size=10, color=C["text_mute"],
                    bg=C["card"]).pack(expand=True)

        # 折线图：各次考试平均总分
        trend_box = tk.Frame(self.trend_card, bg=C["card"])
        trend_box.pack(fill="both", expand=True, padx=10, pady=10)
        W.label(trend_box, "各次考试平均总分", size=11, bold=True,
                bg=C["card"]).pack(anchor="w", padx=6, pady=(4, 0))

        by_date = {}
        for r in self._rows:
            v = helpers.safe_float(r["total_score"])
            if v is None:
                continue
            by_date.setdefault(r["exam_date"], []).append(v)
        dates = sorted(by_date.keys())
        if dates:
            fig2 = Figure(figsize=(3.2, 2.6), dpi=100, facecolor=C["card"])
            ax2 = fig2.add_subplot(111)
            avgs = [sum(by_date[d]) / len(by_date[d]) for d in dates]
            ax2.plot(range(len(dates)), avgs, color="#0FA958", marker="o", linewidth=2,
                     markersize=6, markerfacecolor="white", markeredgewidth=2)
            ax2.set_facecolor(C["card"])
            ax2.set_xticks(range(len(dates)))
            ax2.set_xticklabels([helpers.format_exam_date(d) for d in dates],
                                fontsize=7.5, color=C["text_sub"], rotation=15)
            ax2.tick_params(axis="y", labelsize=8, colors=C["text_mute"])
            for spine in ("top", "right"):
                ax2.spines[spine].set_visible(False)
            ax2.spines["left"].set_color("#DDE5F0")
            ax2.spines["bottom"].set_color("#DDE5F0")
            ax2.grid(axis="y", color="#EEF2F9", linewidth=0.8)
            ax2.set_axisbelow(True)
            if len(avgs) == 1:
                ax2.set_xlim(-0.8, 0.8)
            for i, v in enumerate(avgs):
                ax2.annotate("%.1f" % v, (i, v), textcoords="offset points", xytext=(0, 8),
                             ha="center", fontsize=8, color=C["text"])
            ax2.set_ylim(max(min(avgs) - 8, 0), max(avgs) + 10)
            fig2.tight_layout(pad=0.6)
            canvas2 = FigureCanvasTkAgg(fig2, master=trend_box)
            canvas2.draw()
            widget2 = canvas2.get_tk_widget()
            widget2.configure(bg=C["card"], highlightthickness=0, bd=0)
            widget2.pack(fill="both", expand=True)
            self._figs.append(fig2)
        else:
            W.label(trend_box, "暂无总得分数据", size=10, color=C["text_mute"],
                    bg=C["card"]).pack(expand=True)

    # ---------- 导出 ----------
    def _export(self):
        if not self._rows:
            messagebox.showinfo("提示", "当前范围内没有数据可导出。", parent=self)
            return
        school, grade, year = self._filters()
        path = filedialog.asksaveasfilename(
            parent=self, title="导出平均分统计表", defaultextension=".xlsx",
            initialdir=config.EXPORT_DIR,
            initialfile="项目平均分统计_%s.xlsx" % helpers.timestamp(),
            filetypes=[("Excel 文件", "*.xlsx")])
        if not path:
            return
        try:
            exporter.export_avg_stats(path, school=school, grade=grade, exam_date=year,
                                      by_school=True)
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc), parent=self)
            return
        W.toast(self, "统计表已导出")
        helpers.open_in_explorer(path)
