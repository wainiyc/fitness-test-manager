# -*- coding: utf-8 -*-
"""
ui/widgets.py —— 通用界面组件与主题
------------------------------------------------------------------
统一全站视觉：配色、字体、按钮、卡片、表格、进度弹窗、消息提示。
所有页面都复用这里的组件，保证风格一致。
"""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import config
from utils import helpers

C = config.COLORS
F = config.font


# ==================== 主题 ====================
def setup_theme(root):
    """初始化 ttk 主题（clam 在 Windows 上最可控）。"""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", font=F(10), background=C["bg"], foreground=C["text"])

    # 表格
    style.configure("Treeview",
                    background=C["card"], fieldbackground=C["card"],
                    foreground=C["text"], rowheight=30, borderwidth=0,
                    font=F(10))
    style.configure("Treeview.Heading",
                    background="#EEF3FC", foreground=C["text_sub"],
                    font=F(10, True), relief="flat", padding=(6, 8))
    style.map("Treeview.Heading", background=[("active", "#E3EBFA")])
    style.map("Treeview",
              background=[("selected", C["select"])],
              foreground=[("selected", C["text"])])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    # 下拉框
    style.configure("TCombobox",
                    fieldbackground=C["white"], background=C["white"],
                    bordercolor=C["border"], arrowcolor=C["text_sub"],
                    padding=6, relief="flat")
    style.map("TCombobox",
              fieldbackground=[("readonly", C["white"])],
              bordercolor=[("focus", C["primary"])])
    root.option_add("*TCombobox*Listbox.font", F(10))
    root.option_add("*TCombobox*Listbox.background", C["white"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["primary"])

    # 滚动条
    style.configure("Vertical.TScrollbar", background="#D5DEEB", troughcolor=C["bg"],
                    bordercolor=C["bg"], arrowcolor=C["text_mute"], relief="flat", width=12)
    style.map("Vertical.TScrollbar", background=[("active", "#B9C6D8")])
    style.configure("Horizontal.TScrollbar", background="#D5DEEB", troughcolor=C["bg"],
                    bordercolor=C["bg"], arrowcolor=C["text_mute"], relief="flat")
    style.configure("TProgressbar", background=C["primary"], troughcolor="#E9EEF7",
                    bordercolor="#E9EEF7", lightcolor=C["primary"], darkcolor=C["primary"])
    style.configure("TSeparator", background=C["border"])
    return style


# ==================== 基础控件 ====================
def label(parent, text="", size=10, bold=False, color=None, bg=None, **kw):
    return tk.Label(parent, text=text, font=F(size, bold),
                    fg=color or C["text"], bg=bg or parent["background"], **kw)


def make_button(parent, text, command=None, kind="primary", width=None, size=10, padx=18, pady=8):
    """统一风格按钮（flat + hover）。kind: primary/secondary/danger/ghost/success"""
    palette = {
        "primary":   (C["primary"], C["white"], C["primary_dark"], C["white"]),
        "secondary": ("#EDF2FA", C["text"], "#E1E9F6", C["text"]),
        "danger":    (C["danger"], C["white"], "#C93A3F", C["white"]),
        "success":   (C["success"], C["white"], "#0B8F4A", C["white"]),
        "ghost":     (C["white"], C["primary"], C["primary_light"], C["primary"]),
    }
    bg, fg, hover_bg, hover_fg = palette.get(kind, palette["primary"])
    btn = tk.Button(parent, text=text, command=command, font=F(size, True),
                    bg=bg, fg=fg, activebackground=hover_bg, activeforeground=hover_fg,
                    relief="flat", bd=0, cursor="hand2", padx=padx, pady=pady,
                    highlightthickness=1 if kind == "ghost" else 0,
                    highlightbackground=C["border"], highlightcolor=C["primary"])
    if width:
        btn.configure(width=width)
    btn.bind("<Enter>", lambda e: btn.configure(bg=hover_bg, fg=hover_fg))
    btn.bind("<Leave>", lambda e: btn.configure(bg=bg, fg=fg))
    return btn


def make_check(parent, text, variable, bg=None, size=10):
    """统一样式的复选框（与卡片背景一致）。"""
    bg = bg or C["card"]
    return tk.Checkbutton(parent, text=text, variable=variable, font=F(size),
                          bg=bg, fg=C["text"], activebackground=bg,
                          activeforeground=C["text"], selectcolor=C["white"],
                          bd=0, highlightthickness=0, cursor="hand2", anchor="w")


def make_entry(parent, textvariable=None, width=24, show=None, size=10):
    return tk.Entry(parent, textvariable=textvariable, width=width, font=F(size),
                    bg=C["white"], fg=C["text"], relief="flat", bd=0,
                    highlightthickness=1, highlightbackground=C["border"],
                    highlightcolor=C["primary"], insertbackground=C["text"],
                    show=show, disabledbackground="#F3F6FB")


def make_combo(parent, values, variable=None, width=16, state="readonly"):
    combo = ttk.Combobox(parent, values=values, textvariable=variable, width=width,
                         state=state, font=F(10))
    return combo


class PlaceholderEntry(tk.Frame):
    """带灰色占位提示的输入框（提示文字不参与取值）"""

    def __init__(self, parent, placeholder="", size=11, padx=12):
        super().__init__(parent, bg=C["white"], highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["primary"])
        self._padx = padx
        self.var = tk.StringVar()
        self.entry = tk.Entry(self, textvariable=self.var, font=F(size), bg=C["white"],
                              fg=C["text"], relief="flat", bd=0,
                              insertbackground=C["text"])
        self.entry.pack(fill="both", expand=True, padx=padx, ipady=7)
        self.hint = tk.Label(self, text=placeholder, font=F(size), bg=C["white"],
                             fg=C["text_mute"], cursor="xterm")
        self.hint.place(x=padx + 2, rely=0.5, anchor="w")
        self.var.trace_add("write", lambda *a: self._update())
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())

    def _on_focus_in(self, _e=None):
        self.configure(highlightbackground=C["primary"])
        self._update()

    def _on_focus_out(self, _e=None):
        self.configure(highlightbackground=C["border"])
        self._update()

    def _update(self):
        if self.var.get():
            self.hint.place_forget()
        else:
            self.hint.place(x=self._padx + 2, rely=0.5, anchor="w")

    def set_placeholder(self, text):
        self.hint.configure(text=text)
        self._update()

    def get(self):
        return self.var.get().strip()

    def set(self, value):
        self.var.set("" if value is None else str(value))

    def focus_set(self):
        self.entry.focus_set()


class Card(tk.Frame):
    """白底卡片容器（1px 描边 + 内边距）"""
    def __init__(self, parent, padding=18, bg=None, **kw):
        super().__init__(parent, bg=bg or C["card"], highlightthickness=1,
                         highlightbackground=C["border"], **kw)
        self.body = tk.Frame(self, bg=bg or C["card"])
        self.body.pack(fill="both", expand=True, padx=padding, pady=padding)


class SectionHeader(tk.Frame):
    """页面标题：左侧竖色条 + 主标题 + 副标题"""
    def __init__(self, parent, title, subtitle="", bg=None, accent=None):
        bg = bg or parent["background"]
        super().__init__(parent, bg=bg)
        bar = tk.Frame(self, bg=accent or C["primary"], width=4, height=22)
        bar.pack(side="left", fill="y", padx=(0, 10))
        bar.pack_propagate(False)
        box = tk.Frame(self, bg=bg)
        box.pack(side="left", fill="y")
        label(box, title, size=16, bold=True, bg=bg).pack(anchor="w")
        if subtitle:
            label(box, subtitle, size=9, color=C["text_mute"], bg=bg).pack(anchor="w", pady=(2, 0))


def hline(parent, color=None, pady=0):
    line = tk.Frame(parent, height=1, bg=color or C["border"])
    line.pack(fill="x", pady=pady)
    return line


# ==================== 圆角图标 ====================
def rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


def icon_badge(parent, char, tone="blue", size=44, bg=None):
    """彩色圆角方块 + 单字图标（无需外部图片，任何机器都能显示）"""
    fill, fg = config.CARD_TONES.get(tone, config.CARD_TONES["blue"])
    canvas = tk.Canvas(parent, width=size, height=size, bg=bg or C["card"],
                       highlightthickness=0, bd=0)
    rounded_rect(canvas, 1, 1, size - 1, size - 1, size * 0.28, fill=fill, outline=fill)
    canvas.create_text(size / 2, size / 2 + 1, text=char, fill=fg,
                       font=F(int(size * 0.4), True))
    return canvas


# ==================== 数据表格 ====================
class DataTable(tk.Frame):
    """
    Treeview 封装：带滚动条、斑马纹、空状态提示、双击回调。
    columns: [(key, 中文表头, 宽度, 对齐)] 对齐 = 'w'/'center'
    """
    def __init__(self, parent, columns, height=14, on_double=None, on_select=None,
                 sortable=True):
        super().__init__(parent, bg=C["card"], highlightthickness=1,
                         highlightbackground=C["border"])
        self.columns = columns
        self.keys = [c[0] for c in columns]
        self._on_double = on_double
        self._rows_cache = []
        self._sort_idx = None
        self._sort_desc = False
        self._headers = {c[0]: c[1] for c in columns}
        self.sortable = sortable

        wrap = tk.Frame(self, bg=C["card"])
        wrap.pack(fill="both", expand=True, padx=1, pady=1)

        self.tree = ttk.Treeview(wrap, columns=self.keys, show="headings",
                                 height=height, selectmode="browse")
        self._anchors = {c[0]: c[3] for c in columns}
        for idx, (key, title, width, anchor) in enumerate(columns):
            # 表头对齐跟随该列数据对齐，避免“列名居中、数据靠左”的错位观感
            self.tree.heading(key, text=title, anchor=anchor if anchor == "center" else "w",
                              command=(lambda i=idx: self._sort_by(i)) if sortable else "")
            self.tree.column(key, width=width, anchor="center" if anchor == "center" else "w",
                             stretch=True, minwidth=max(50, int(width * 0.6)))
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.hsb = hsb
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self._hsb_visible = True
        self._hsb_after = None
        self.tree.bind("<Configure>", self._sync_scrollbar)
        self.bind("<Destroy>", self._cancel_pending, add="+")

        self.tree.tag_configure("odd", background=C["row_alt"])
        self.tree.tag_configure("even", background=C["card"])
        self.tree.tag_configure("warn", foreground=C["danger"])
        if on_double:
            self.tree.bind("<Double-1>", lambda e: self._double())
        if on_select:
            self.tree.bind("<<TreeviewSelect>>", lambda e: on_select())

        self.empty_label = tk.Label(self, text="暂无数据", font=F(10),
                                    fg=C["text_mute"], bg=C["card"])

    def _sync_scrollbar(self, _event=None):
        """尺寸变化时延迟合并处理，避免最大化/还原时反复重排造成拖影。"""
        if self._hsb_after is not None:
            try:
                self.after_cancel(self._hsb_after)
            except tk.TclError:
                pass
        self._hsb_after = self.after(90, self._apply_scrollbar)

    def _cancel_pending(self, event=None):
        if event is not None and getattr(event, "widget", None) is not self:
            return
        if self._hsb_after is not None:
            try:
                self.after_cancel(self._hsb_after)
            except Exception:
                pass
            self._hsb_after = None

    def _apply_scrollbar(self):
        self._hsb_after = None
        try:
            first, last = self.tree.xview()
            need = (last - first) < 0.999
            if need == self._hsb_visible:
                return          # 状态没变就不动，避免触发布局重算
            self._hsb_visible = need
            if need:
                self.hsb.grid()
            else:
                self.hsb.grid_remove()
        except tk.TclError:
            pass

    def set_rows(self, rows, empty_text="暂无数据"):
        """rows: [(iid, [values...]) 或 [values...]]"""
        self._empty_text = empty_text
        self._rows_cache = []
        for i, row in enumerate(rows):
            if len(row) == 2 and isinstance(row[1], (list, tuple)) and isinstance(row[0], str):
                iid, values = row
            else:
                iid, values = str(i), row
            self._rows_cache.append((iid, list(values)))
        self._render()

    def _render(self):
        rows = list(self._rows_cache)
        if self._sort_idx is not None and self.sortable:
            def key(item):
                values = item[1]
                val = values[self._sort_idx] if self._sort_idx < len(values) else ""
                text = str(val).strip()
                num = helpers.safe_float(text) if text else None
                empty = 1 if text in ("", "—") else 0
                if num is None:
                    return (empty, 0, text)
                return (empty, 1, num)
            try:
                rows.sort(key=key, reverse=self._sort_desc)
            except Exception:
                pass
        self.tree.delete(*self.tree.get_children())
        for i, (iid, values) in enumerate(rows):
            tag = "odd" if i % 2 else "even"
            self.tree.insert("", "end", iid=iid, values=values, tags=(tag,))
        if rows:
            self.empty_label.place_forget()
        else:
            self.empty_label.configure(text=getattr(self, "_empty_text", "暂无数据"))
            self.empty_label.place(relx=0.5, rely=0.5, anchor="center")
        self.after(60, self._sync_scrollbar)

    def _sort_by(self, idx):
        if self._sort_idx == idx:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_idx = idx
            self._sort_desc = True   # 默认降序：分数从高到低
        for i, key in enumerate(self.keys):
            title = self._headers.get(key, "")
            if i == idx:
                title = title + (" ↓" if self._sort_desc else " ↑")
            anchor = getattr(self, "_anchors", {}).get(key, "center")
            self.tree.heading(key, text=title,
                              anchor=anchor if anchor == "center" else "w")
        self._render()

    def selected_iid(self):
        sel = self.tree.selection()
        return sel[0] if sel else None

    def _double(self):
        iid = self.selected_iid()
        if iid is not None and self._on_double:
            self._on_double(iid)


# ==================== 顶部提示 ====================
def toast(widget, message, kind="success", duration=2600):
    """右上角浮层提示，自动消失。"""
    colors = {
        "success": (C["success"], "✓"),
        "error": (C["danger"], "!"),
        "info": (C["primary"], "i"),
        "warning": (C["warning"], "!"),
    }
    color, glyph = colors.get(kind, colors["info"])
    try:
        top = widget.winfo_toplevel()
        box = tk.Frame(top, bg=color, padx=14, pady=9)
        tk.Label(box, text="%s  %s" % (glyph, message), bg=color, fg="white",
                 font=F(10, True)).pack()
        box.place(relx=0.99, y=18, anchor="ne")
        top.after(duration, box.destroy)
    except tk.TclError:
        pass


# ==================== 确认对话框 ====================
def confirm(parent, title, message, ok_text="确定", danger=False):
    """统一确认框，返回 True/False。"""
    return messagebox.askyesno(
        title, message, parent=parent,
        icon="warning" if danger else "question",
        default="no" if danger else "yes",
    )


def double_confirm(parent, title, message, word="删除"):
    """高危操作：两段确认（第二段要求点两次），返回 True/False。"""
    if not messagebox.askyesno(
            "⚠ " + title,
            message + "\n\n此操作不可撤销，是否继续？",
            parent=parent, icon="warning", default="no"):
        return False
    return messagebox.askyesno(
        "再次确认",
        "请再次确认：确实要%s吗？" % word,
        parent=parent, icon="warning", default="no")


def ask_three(parent, title, message, options):
    """三选弹窗（用于覆盖/跳过/取消）。返回所选索引或 None。"""
    dlg = tk.Toplevel(parent)
    dlg.title(title)
    dlg.configure(bg=C["card"])
    dlg.transient(parent.winfo_toplevel())
    dlg.grab_set()
    dlg.resizable(False, False)
    result = {"value": None}

    tk.Label(dlg, text=title, font=F(13, True), bg=C["card"], fg=C["text"]).pack(
        anchor="w", padx=24, pady=(20, 6))
    tk.Label(dlg, text=message, font=F(10), bg=C["card"], fg=C["text_sub"],
             justify="left", wraplength=460).pack(anchor="w", padx=24)

    btn_row = tk.Frame(dlg, bg=C["card"])
    btn_row.pack(fill="x", padx=20, pady=(18, 20))
    kinds = ["primary", "secondary", "ghost"]

    def choose(idx):
        result["value"] = idx
        dlg.destroy()

    for i, text in enumerate(options):
        handler = (lambda: choose(None)) if text == "取消" else (lambda i=i: choose(i))
        b = make_button(btn_row, text, handler,
                        kind=kinds[i] if i < len(kinds) else "secondary")
        b.pack(side="left", padx=6)
    if "取消" not in options:
        make_button(btn_row, "取消", lambda: choose(None), kind="ghost").pack(side="right",
                                                                             padx=6)

    dlg.update_idletasks()
    x = parent.winfo_toplevel().winfo_rootx() + 220
    y = parent.winfo_toplevel().winfo_rooty() + 200
    dlg.geometry("+%d+%d" % (x, y))
    parent.winfo_toplevel().wait_window(dlg)
    return result["value"]


# ==================== 后台任务 + 进度弹窗 ====================
class ProgressDialog(tk.Toplevel):
    """模态进度框：显示进度条与文字，防止长任务"假死"。"""

    def __init__(self, parent, title="处理中", message="请稍候…"):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        self.grab_set()

        box = tk.Frame(self, bg=C["card"], padx=26, pady=22)
        box.pack(fill="both", expand=True)
        tk.Label(box, text=title, font=F(12, True), bg=C["card"], fg=C["text"]).pack(anchor="w")
        self.msg = tk.Label(box, text=message, font=F(10), bg=C["card"], fg=C["text_sub"])
        self.msg.pack(anchor="w", pady=(6, 14))
        self.bar = ttk.Progressbar(box, mode="indeterminate", length=360)
        self.bar.pack(fill="x")
        self.bar.start(14)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - 430) // 2
        y = pw.winfo_rooty() + 220
        self.geometry("430x140+%d+%d" % (max(x, 0), max(y, 0)))

    def set_progress(self, done, total, text=None):
        if text:
            self.msg.configure(text=text)
        if total and total > 0:
            if str(self.bar["mode"]) != "determinate":
                self.bar.stop()
                self.bar.configure(mode="determinate", maximum=total)
            self.bar["value"] = min(done, total)
            self.update_idletasks()


def run_with_progress(parent, title, worker, on_done=None, on_error=None, message="正在处理…"):
    """
    在后台线程执行 worker(progress_cb)，主线程显示进度框。
    worker 返回值会传给 on_done(result)；异常传给 on_error(exc)。
    progress_cb(done, total, text) 可从 worker 中调用。
    """
    dlg = ProgressDialog(parent, title=title, message=message)
    q = queue.Queue()

    def progress_cb(done, total, text=None):
        q.put(("progress", (done, total, text)))

    def run():
        try:
            result = worker(progress_cb)
            q.put(("done", result))
        except Exception as exc:  # noqa: BLE001 统一交给界面提示
            q.put(("error", exc))

    threading.Thread(target=run, daemon=True).start()

    def alive():
        try:
            return bool(parent.winfo_exists())
        except tk.TclError:
            return False

    def close_dialog():
        try:
            dlg.grab_release()
            dlg.destroy()
        except tk.TclError:
            pass

    def safe_call(func, arg):
        # 窗口在处理过程中被关掉时，回调里的 TclError 不该弹错误框
        if func is None or not alive():
            return
        try:
            func(arg)
        except tk.TclError:
            pass

    def poll():
        if not alive():
            close_dialog()
            return
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == "progress":
                    done, total, text = payload
                    dlg.set_progress(done, total, text)
                elif kind == "done":
                    close_dialog()
                    safe_call(on_done, payload)
                    return
                elif kind == "error":
                    close_dialog()
                    if on_error and alive():
                        try:
                            on_error(payload)
                        except tk.TclError:
                            pass
                    elif alive():
                        try:
                            messagebox.showerror("出错了", str(payload), parent=parent)
                        except tk.TclError:
                            pass
                    return
        except queue.Empty:
            pass
        try:
            parent.after(120, poll)
        except tk.TclError:
            pass

    parent.after(120, poll)
    return dlg


# ==================== 滚动容器 ====================
class ScrollFrame(tk.Frame):
    """可纵向滚动的容器，内部内容放 self.inner。"""

    def __init__(self, parent, bg=None):
        super().__init__(parent, bg=bg or C["bg"])
        self.canvas = tk.Canvas(self, bg=bg or C["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.vsb = vsb
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self._sb_visible = True
        self._sb_after = None
        self.bind("<Destroy>", self._cancel_pending, add="+")
        self.inner = tk.Frame(self.canvas, bg=bg or C["bg"])
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_wheel, add="+")

    def _on_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._sync_scrollbar()

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)
        self._sync_scrollbar()

    def _sync_scrollbar(self):
        """尺寸变化时延迟合并处理，避免反复 pack 造成整页重绘。"""
        if self._sb_after is not None:
            try:
                self.after_cancel(self._sb_after)
            except tk.TclError:
                pass
        self._sb_after = self.after(90, self._apply_scrollbar)

    def _cancel_pending(self, event=None):
        if event is not None and getattr(event, "widget", None) is not self:
            return
        if self._sb_after is not None:
            try:
                self.after_cancel(self._sb_after)
            except Exception:
                pass
            self._sb_after = None

    def _apply_scrollbar(self):
        self._sb_after = None
        try:
            bbox = self.canvas.bbox("all")
            height = (bbox[3] - bbox[1]) if bbox else 0
            need = height > self.canvas.winfo_height() + 2
            if need == self._sb_visible:
                return          # 状态没变就不动
            self._sb_visible = need
            if need:
                self.vsb.pack(side="right", fill="y")
            else:
                self.vsb.pack_forget()
        except tk.TclError:
            pass

    def _on_wheel(self, event):
        """只有内容超出可视区域时才响应滚轮，避免整页跳动。"""
        try:
            bbox = self.canvas.bbox("all")
            if not bbox:
                return
            content_h = bbox[3] - bbox[1]
            if content_h <= self.canvas.winfo_height() + 2:
                return
            widget = self.winfo_containing(event.x_root, event.y_root)
            if widget is None:
                return
            # 只处理指针在本滚动容器内的情形
            w = widget
            while w is not None:
                if w is self:
                    break
                w = getattr(w, "master", None)
            if w is not self:
                return
            self.canvas.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass


class FormRow:
    """表单一行：标签 + 输入框（带校验提示位）"""

    def __init__(self, parent, text, width=26, required=False, bg=None):
        bg = bg or parent["background"]
        self.frame = tk.Frame(parent, bg=bg)
        self.frame.pack(fill="x", pady=6)
        tk.Label(self.frame, text=("* " if required else "") + text, font=F(10),
                 bg=bg, fg=C["text_sub"], width=10, anchor="w").pack(side="left")
        self.var = tk.StringVar()
        self.entry = make_entry(self.frame, self.var, width=width)
        self.entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 4))
        return

    def get(self):
        return self.var.get().strip()

    def set(self, value):
        self.var.set("" if value is None else str(value))


# ==================== 考试日期选择（年月） ====================
class ExamDatePicker(tk.Frame):
    """年月选择器：两个下拉框，值以 YYYY-MM 保存。"""

    def __init__(self, parent, bg=None, years_back=8, years_ahead=2, width=8):
        bg = bg or C["card"]
        super().__init__(parent, bg=bg)
        import datetime
        today = datetime.date.today()
        years = [str(y) for y in range(today.year - years_back, today.year + years_ahead + 1)]
        months = ["%02d" % m for m in range(1, 13)]
        self.year_var = tk.StringVar(value=str(today.year))
        self.month_var = tk.StringVar(value="%02d" % today.month)
        self.year_combo = ttk.Combobox(self, values=years, textvariable=self.year_var,
                                       width=width, state="readonly", font=F(10))
        self.year_combo.pack(side="left", ipady=2)
        tk.Label(self, text="年", font=F(10), bg=bg, fg=C["text_sub"]).pack(side="left", padx=(3, 8))
        self.month_combo = ttk.Combobox(self, values=months, textvariable=self.month_var,
                                        width=4, state="readonly", font=F(10))
        self.month_combo.pack(side="left", ipady=2)
        tk.Label(self, text="月", font=F(10), bg=bg, fg=C["text_sub"]).pack(side="left", padx=(3, 0))

    def get(self):
        year = self.year_var.get().strip()
        month = self.month_var.get().strip()
        if not year or not month:
            return ""
        try:
            return "%04d-%02d" % (int(year), int(month))
        except ValueError:
            return ""

    def set(self, exam_date):
        text = helpers.parse_exam_date(exam_date)
        if text:
            self.year_var.set(text[:4])
            self.month_var.set(text[5:])
            years = list(self.year_combo.cget("values"))
            if text[:4] not in years:
                years.append(text[:4])
                self.year_combo.configure(values=sorted(set(years)))


# ==================== 密码确认 ====================
class PasswordDialog(tk.Toplevel):
    """修改成绩前需要输入登录密码确认。"""

    def __init__(self, parent, title="需要密码确认", message="修改成绩需要验证登录密码："):
        super().__init__(parent)
        self.result = False
        self.title(title)
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        tk.Label(body, text=title, font=F(13, True), bg=C["card"], fg=C["text"]).pack(anchor="w")
        tk.Label(body, text=message, font=F(10), bg=C["card"], fg=C["text_sub"],
                 justify="left", wraplength=340).pack(anchor="w", pady=(8, 14))
        self.var = tk.StringVar()
        entry = make_entry(body, self.var, width=26, show="●", size=11)
        entry.pack(fill="x", ipady=7)
        entry.focus_set()
        entry.bind("<Return>", lambda e: self._ok())
        self.tip = tk.Label(body, text="", font=F(9), bg=C["card"], fg=C["danger"])
        self.tip.pack(anchor="w", pady=(6, 0))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))
        make_button(row, "确认", self._ok, kind="primary").pack(side="right")
        make_button(row, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _ok(self):
        import db
        if db.verify_password(self.var.get()):
            self.result = True
            self.destroy()
        else:
            self.tip.configure(text="密码不正确，无法修改成绩")
            self.var.set("")

    @classmethod
    def ask(cls, parent, title="需要密码确认", message="修改成绩需要验证登录密码："):
        dlg = cls(parent, title=title, message=message)
        parent.winfo_toplevel().wait_window(dlg)
        return dlg.result


class OpPasswordDialog(tk.Toplevel):
    """危险操作确认：输入“二次密码”（与登录密码不同）。"""

    def __init__(self, parent, title="需要二次密码", message="危险操作需要验证二次密码："):
        super().__init__(parent)
        self.result = False
        self.title(title)
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        tk.Label(body, text=title, font=F(13, True), bg=C["card"],
                 fg=C["text"]).pack(anchor="w")
        tk.Label(body, text=message, font=F(10), bg=C["card"], fg=C["text_sub"],
                 justify="left", wraplength=360).pack(anchor="w", pady=(8, 6))
        tk.Label(body, text="（这是二次密码，不是登录密码）", font=F(9), bg=C["card"],
                 fg=C["text_mute"]).pack(anchor="w", pady=(0, 10))
        self.var = tk.StringVar()
        entry = make_entry(body, self.var, width=26, show="●", size=11)
        entry.pack(fill="x", ipady=7)
        entry.focus_set()
        entry.bind("<Return>", lambda e: self._ok())
        self.tip = tk.Label(body, text="", font=F(9), bg=C["card"], fg=C["danger"])
        self.tip.pack(anchor="w", pady=(6, 0))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))
        make_button(row, "确认", self._ok, kind="primary").pack(side="right")
        make_button(row, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _ok(self):
        import db
        if db.verify_op_password(self.var.get()):
            self.result = True
            self.destroy()
        else:
            self.tip.configure(text="二次密码不正确")
            self.var.set("")


class SetOpPasswordDialog(tk.Toplevel):
    """首次设置二次密码（两个输入框，至少 6 位）。"""

    def __init__(self, parent, title="设置二次密码",
                 message="危险操作（改成绩、删除、覆盖更新）需要单独的二次密码，请先设置："):
        super().__init__(parent)
        self.result = False
        self.title(title)
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        tk.Label(body, text=title, font=F(13, True), bg=C["card"],
                 fg=C["text"]).pack(anchor="w")
        tk.Label(body, text=message, font=F(10), bg=C["card"], fg=C["text_sub"],
                 justify="left", wraplength=380).pack(anchor="w", pady=(8, 12))

        self.var = tk.StringVar()
        self.var2 = tk.StringVar()
        for label, var in (("设置二次密码", self.var), ("再输入一次", self.var2)):
            tk.Label(body, text=label, font=F(10), bg=C["card"],
                     fg=C["text_sub"]).pack(anchor="w", pady=(6, 2))
            e = make_entry(body, var, width=28, show="●", size=11)
            e.pack(fill="x", ipady=6)
        self.tip = tk.Label(body, text="", font=F(9), bg=C["card"], fg=C["danger"])
        self.tip.pack(anchor="w", pady=(8, 0))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(12, 0))
        make_button(row, "保存", self._ok, kind="primary").pack(side="right")
        make_button(row, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _ok(self):
        import db
        pwd, pwd2 = self.var.get().strip(), self.var2.get().strip()
        if len(pwd) < 6:
            self.tip.configure(text="二次密码至少 6 位")
            return
        if pwd != pwd2:
            self.tip.configure(text="两次输入不一致")
            return
        db.set_op_password(pwd)
        self.result = True
        self.destroy()


def ask_op(parent, title="需要二次密码", message="危险操作需要验证二次密码：") -> bool:
    """
    统一入口：没设过二次密码就先引导设置；设过则校验。
    返回 True 表示已通过（或刚设置成功）。
    """
    import db
    if not db.has_op_password():
        dlg = SetOpPasswordDialog(parent)
        parent.winfo_toplevel().wait_window(dlg)
        if not dlg.result:
            return False
        toast(parent, "二次密码已设置，请牢记")
        return True
    dlg = OpPasswordDialog(parent, title=title, message=message)
    parent.winfo_toplevel().wait_window(dlg)
    return dlg.result


class NewPasswordDialog(tk.Toplevel):
    """设置新密码（两次输入），返回明文密码或 None。"""

    def __init__(self, parent, title="设置密码", message="", min_len=6):
        super().__init__(parent)
        self.value = None
        self.min_len = min_len
        self.title(title)
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        tk.Label(body, text=title, font=F(13, True), bg=C["card"],
                 fg=C["text"]).pack(anchor="w")
        if message:
            tk.Label(body, text=message, font=F(10), bg=C["card"], fg=C["text_sub"],
                     justify="left", wraplength=380).pack(anchor="w", pady=(8, 12))
        self.var = tk.StringVar()
        self.var2 = tk.StringVar()
        for label, var in (("新密码", self.var), ("再输入一次", self.var2)):
            tk.Label(body, text=label, font=F(10), bg=C["card"],
                     fg=C["text_sub"]).pack(anchor="w", pady=(6, 2))
            make_entry(body, var, width=28, show="●", size=11).pack(fill="x", ipady=6)
        self.tip = tk.Label(body, text="", font=F(9), bg=C["card"], fg=C["danger"])
        self.tip.pack(anchor="w", pady=(8, 0))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(12, 0))
        make_button(row, "确定", self._ok, kind="primary").pack(side="right")
        make_button(row, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _ok(self):
        a, b = self.var.get().strip(), self.var2.get().strip()
        if len(a) < self.min_len:
            self.tip.configure(text="密码至少 %d 位" % self.min_len)
            return
        if a != b:
            self.tip.configure(text="两次输入不一致")
            return
        self.value = a
        self.destroy()


def ask_new_password(parent, title="设置密码", message="", min_len=6):
    dlg = NewPasswordDialog(parent, title=title, message=message, min_len=min_len)
    parent.winfo_toplevel().wait_window(dlg)
    return dlg.value


class RecoveryCodeDialog(tk.Toplevel):
    """展示恢复码（只在生成时显示一次）。"""

    def __init__(self, parent, code, title="恢复码",
                 message="忘记登录密码时，可用这串恢复码解锁数据库。请抄下来离线保存："):
        super().__init__(parent)
        self.result = False
        self.title(title)
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        tk.Label(body, text=title, font=F(13, True), bg=C["card"],
                 fg=C["text"]).pack(anchor="w")
        tk.Label(body, text=message, font=F(10), bg=C["card"], fg=C["text_sub"],
                 justify="left", wraplength=420).pack(anchor="w", pady=(8, 12))
        tk.Label(body, text=code, font=F(15, True), bg="#F3F6FC", fg=C["text"],
                 padx=16, pady=12).pack(fill="x")
        tk.Label(body, text="这串码只显示这一次，关闭后无法再查看（可以重新生成，但旧的会失效）",
                 font=F(9), bg=C["card"], fg=C["danger"], wraplength=420,
                 justify="left").pack(anchor="w", pady=(8, 0))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))
        make_button(row, "我已抄好", self._ok, kind="primary").pack(side="right")
        make_button(row, "复制", lambda: self._copy(code), kind="secondary").pack(
            side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _copy(self, code):
        try:
            self.clipboard_clear()
            self.clipboard_append(code)
            toast(self, "已复制到剪贴板")
        except tk.TclError:
            pass

    def _ok(self):
        self.result = True
        self.destroy()


def show_recovery_code(parent, code, **kwargs) -> bool:
    dlg = RecoveryCodeDialog(parent, code, **kwargs)
    parent.winfo_toplevel().wait_window(dlg)
    return dlg.result


# ==================== 异常数据自动导出 ====================
def auto_export_errors(parent, errors, title="导入异常数据", default_name=None,
                       extra_columns=None):
    """
    导入出现异常时立即弹出保存框导出异常数据（含备注原因）；
    用户取消时自动存到 导出报表 目录，保证数据不丢。
    返回导出路径或 None。
    """
    if not errors:
        return None
    from tkinter import filedialog, messagebox
    from utils import exporter
    config.ensure_dirs()
    name = default_name or ("%s_%s.xlsx" % (title, helpers.timestamp()))
    path = filedialog.asksaveasfilename(
        parent=parent, title="导出本次异常数据（含异常原因）", defaultextension=".xlsx",
        initialdir=config.EXPORT_DIR, initialfile=name,
        filetypes=[("Excel 文件", "*.xlsx")])
    if not path:
        path = helpers.unique_path(config.EXPORT_DIR, name)
    try:
        out = exporter.write_error_report(errors, path, title=title,
                                          extra_columns=extra_columns)
    except Exception as exc:
        messagebox.showerror("导出异常数据失败", str(exc), parent=parent)
        return None
    toast(parent, "异常数据已导出（%d 条）" % len(errors), kind="warning")
    try:
        helpers.open_in_explorer(out)
    except Exception:
        pass
    return out
