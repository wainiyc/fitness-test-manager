# -*- coding: utf-8 -*-
"""
main.py —— 程序入口
------------------------------------------------------------------
初中学生体测成绩管理系统（单机版）
启动流程：设置 DPI -> 初始化数据库（首次自动建库）-> 自动备份 -> 登录 -> 主界面

打包命令（生成单文件 exe）：
    pyinstaller --onefile --windowed --name 体测记录 --icon assets/icon.ico \
                --add-data "assets;assets" main.py
"""
import os
import sys
import traceback

# 确保打包后也能正确 import 本目录模块
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import tkinter as tk
from tkinter import messagebox

import config
import db


def resource_path(*parts):
    """打包后资源位于临时解包目录 _MEIPASS。"""
    base = getattr(sys, "_MEIPASS", BASE_DIR)
    return os.path.join(base, *parts)


def enable_dpi_awareness():
    """Windows 高分屏清晰显示。"""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# ==================== 主窗口 ====================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.withdraw()  # 初始化期间先隐藏，避免白屏闪烁
        self.title("%s  v%s" % (config.APP_TITLE, config.APP_VERSION))
        self.configure(bg=config.COLORS["bg"])
        self.minsize(1080, 700)

        self.last_import_errors = []
        self.shell = None

        self._setup_window()
        self._set_icon()

        from ui import widgets as W
        W.setup_theme(self)

        # 只保证目录存在；数据库要等登录解锁密钥后再打开
        config.ensure_dirs()

        self.container = tk.Frame(self, bg=config.COLORS["bg"])
        self.container.pack(fill="both", expand=True)

        self.report_callback_exception = self._on_tk_error
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._resize_after = None
        self.bind("<Configure>", self._on_root_configure, add="+")
        self.after(60, self._boot)

    # ---------- 窗口 ----------
    def _setup_window(self):
        w, h = 1240, 800
        try:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            if sh < 860:
                h = max(700, sh - 80)
            if sw < 1280:
                w = max(1000, sw - 80)
            x = max((sw - w) // 2, 0)
            y = max((sh - h) // 2 - 20, 0)
            self.geometry("%dx%d+%d+%d" % (w, h, x, y))
        except tk.TclError:
            self.geometry("%dx%d" % (w, h))

    def _set_icon(self):
        png = resource_path("assets", "icon.png")
        try:
            if os.path.exists(png):
                self._icon_img = tk.PhotoImage(file=png)
                self.iconphoto(True, self._icon_img)
                return
        except Exception:
            pass
        try:
            ico = resource_path("assets", "icon.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

    def _boot(self):
        self.deiconify()
        self._restore_window_state()
        self.show_login()

    # ---------- 窗口状态 ----------
    def _restore_window_state(self):
        """默认最大化启动；之后记住上次是最大化还是普通窗口（含尺寸）。"""
        try:
            if not db.has_key():
                # 登录前库还锁着（加密），不能读设置，直接用默认最大化
                self.after(120, lambda: self._safe_zoom())
                return
            state = db.get_setting("win_state", "")
            geo = db.get_setting("win_geometry", "")
            if state == "normal" and geo and "x" in geo:
                try:
                    self.geometry(geo)
                    return
                except tk.TclError:
                    pass
            self.after(120, lambda: self._safe_zoom())
        except Exception:
            pass

    def _safe_zoom(self):
        try:
            self.state("zoomed")
        except tk.TclError:
            pass

    def _save_window_state(self):
        """关闭时记住窗口状态（仅在已解锁、能读写库时）。"""
        if not db.has_key():
            return
        try:
            zoomed = self.state() == "zoomed"
            db.set_setting("win_state", "zoomed" if zoomed else "normal")
            if not zoomed:
                db.set_setting("win_geometry", self.geometry())
        except Exception:
            pass

    def _on_close(self):
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except Exception:
                pass
            self._resize_after = None
        self._save_window_state()
        self.destroy()

    def _on_root_configure(self, _event=None):
        """窗口尺寸变化时只做延迟补绘，避免放大/缩小时残留黑块。"""
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
        self._resize_after = self.after(160, self._after_resize)

    def _after_resize(self):
        self._resize_after = None
        try:
            if not self.winfo_exists():
                return
            self.update_idletasks()
        except tk.TclError:
            pass

    # ---------- 登录 / 主界面 ----------
    def show_login(self):
        for child in self.container.winfo_children():
            child.destroy()
        self.shell = None
        from ui.login import LoginView
        view = LoginView(self.container, on_success=self.show_main)
        view.pack(fill="both", expand=True)
        self.title("%s  v%s" % (config.APP_TITLE, config.APP_VERSION))

    def show_main(self):
        for child in self.container.winfo_children():
            child.destroy()
        self.shell = MainShell(self.container, self)
        self.shell.pack(fill="both", expand=True)
        self.shell.show_page("home")
        # 解锁成功后再做启动备份（此时库已是加密状态）
        try:
            db.backup_db("startup")
        except Exception:
            pass

    # ---------- 供各页面调用 ----------
    def show_page(self, key, **kwargs):
        if not self.shell:
            return
        self.shell.show_page(key, **kwargs)

    def refresh_home_later(self):
        if self.shell and "home" in self.shell.pages:
            self.after(250, self.shell.pages["home"].refresh)

    def quick_backup(self):
        from ui import widgets as W
        try:
            path = db.backup_db("manual")
        except Exception as exc:
            messagebox.showerror("备份失败", str(exc), parent=self)
            return
        W.toast(self.container, "备份成功：%s" % os.path.basename(path))
        self.refresh_home_later()

    def reload_after_restore(self):
        """恢复数据库后刷新所有已建页面。"""
        if not self.shell:
            return
        for page in self.shell.pages.values():
            for method in ("refresh", "on_show"):
                fn = getattr(page, method, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass

    def _on_tk_error(self, exc, val, tb):
        detail = "".join(traceback.format_exception(exc, val, tb))
        try:
            log_path = os.path.join(config.APP_DIR, "error.log")
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(detail + "\n")
        except OSError:
            pass
        try:
            messagebox.showerror(
                "程序出现异常",
                "操作未完成，错误信息如下：\n\n%s\n\n详细信息已记录到 error.log"
                % ("".join(traceback.format_exception_only(exc, val)).strip()))
        except Exception:
            pass


# ==================== 主界面框架 ====================
NAV_GROUPS = [
    ("概览", [("home", "工", "工作台")]),
    ("教务管理", [("students", "生", "学生管理"),
                  ("scores_import", "入", "体测导入"),
                  ("scores_maintain", "改", "体测维护"),
                  ("daily", "日", "日常考核"),
                  ("skill", "技", "专项技能"),
                  ("query", "查", "成绩查询")]),
    ("数据应用", [("stats", "统", "统计分析"),
                  ("reports", "报", "报表导出")]),
    ("系统", [("settings", "设", "系统设置")]),
]


class NavItem(tk.Frame):
    def __init__(self, parent, char, text, command):
        super().__init__(parent, bg=config.COLORS["sidebar"], cursor="hand2")
        C = config.COLORS
        self.command = command
        self.active = False

        self.icon = tk.Label(self, text=char, font=config.font(11, True),
                             bg=C["sidebar"], fg="#7E93BA", width=3)
        self.icon.pack(side="left", padx=(10, 0), pady=9)
        self.text = tk.Label(self, text=text, font=config.font(10), bg=C["sidebar"],
                             fg=C["sidebar_text"], anchor="w")
        self.text.pack(side="left", fill="x", expand=True)

        for w in (self, self.icon, self.text):
            w.bind("<Button-1>", lambda e: self.command())
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)

    def _enter(self, _e=None):
        if not self.active:
            for w in (self, self.icon, self.text):
                w.configure(bg=config.COLORS["sidebar_hover"])

    def _leave(self, _e=None):
        if not self.active:
            for w in (self, self.icon, self.text):
                w.configure(bg=config.COLORS["sidebar"])

    def set_active(self, flag):
        C = config.COLORS
        self.active = flag
        bg = C["sidebar_active"] if flag else C["sidebar"]
        fg = "#FFFFFF" if flag else C["sidebar_text"]
        for w in (self, self.icon, self.text):
            w.configure(bg=bg)
        self.icon.configure(fg="#FFFFFF" if flag else "#7E93BA")
        self.text.configure(fg=fg, font=config.font(10, flag))


class MainShell(tk.Frame):
    PAGE_CLASSES = {}

    def __init__(self, parent, app):
        super().__init__(parent, bg=config.COLORS["bg"])
        self.app = app
        self.pages = {}
        self.nav_items = {}
        self.current = None
        self._build()
        self._register_pages()

    def _register_pages(self):
        # 延迟导入，减少启动耗时
        from ui.home import HomePage
        from ui.students import StudentsPage
        from ui.scores import ScoresImportPage, ScoresMaintainPage
        from ui.daily import DailyPage
        from ui.skill import SkillPage
        from ui.query import QueryPage
        from ui.stats import StatsPage
        from ui.reports import ReportsPage
        from ui.settings import SettingsPage

        MainShell.PAGE_CLASSES = {
            "home": HomePage,
            "students": StudentsPage,
            "scores_import": ScoresImportPage,
            "scores_maintain": ScoresMaintainPage,
            "daily": DailyPage,
            "skill": SkillPage,
            "query": QueryPage,
            "stats": StatsPage,
            "reports": ReportsPage,
            "settings": SettingsPage,
        }

    def _build(self):
        C = config.COLORS
        # 侧边栏
        side = tk.Frame(self, bg=C["sidebar"], width=212)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        brand = tk.Frame(side, bg=C["sidebar"])
        brand.pack(fill="x", pady=(22, 18), padx=16)
        logo = tk.Canvas(brand, width=38, height=38, bg=C["sidebar"], highlightthickness=0)
        logo.pack(side="left")
        from ui.widgets import rounded_rect
        rounded_rect(logo, 1, 1, 37, 37, 10, fill=C["primary"], outline=C["primary"])
        logo.create_text(19, 20, text="体", fill="white", font=config.font(15, True))
        box = tk.Frame(brand, bg=C["sidebar"])
        box.pack(side="left", padx=10)
        tk.Label(box, text="体测记录", font=config.font(12, True), bg=C["sidebar"],
                 fg="white").pack(anchor="w")
        tk.Label(box, text="成绩管理系统", font=config.font(8), bg=C["sidebar"],
                 fg="#7E93BA").pack(anchor="w")

        for group, items in NAV_GROUPS:
            tk.Label(side, text=group, font=config.font(8), bg=C["sidebar"],
                     fg="#5F7398", anchor="w").pack(fill="x", padx=22, pady=(12, 4))
            for key, char, text in items:
                item = NavItem(side, char, text, lambda k=key: self.show_page(k))
                item.pack(fill="x", padx=10, pady=1)
                self.nav_items[key] = item

        bottom = tk.Frame(side, bg=C["sidebar"])
        bottom.pack(side="bottom", fill="x", pady=14, padx=14)
        lock = tk.Button(bottom, text="锁定并返回登录", font=config.font(9),
                         bg="#233152", fg="#C7D2E5", activebackground="#2C3E66",
                         activeforeground="white", relief="flat", bd=0, cursor="hand2",
                         pady=8, command=self.app.show_login)
        lock.pack(fill="x")
        tk.Label(bottom, text="v%s · 单机离线版" % config.APP_VERSION,
                 font=config.font(8), bg=C["sidebar"], fg="#5F7398").pack(pady=(8, 0))

        # 内容区
        self.content = tk.Frame(self, bg=C["bg"])
        self.content.pack(side="left", fill="both", expand=True)
        self._build_topbar()

    def _build_topbar(self):
        """内容区顶部状态条：版本号 + 作者寄语（V4.1.4）"""
        C = config.COLORS
        bar = tk.Frame(self.content, bg="#FFFFFF")
        bar.pack(side="top", fill="x")
        inner = tk.Frame(bar, bg="#FFFFFF")
        inner.pack(fill="x", padx=(24, 18), pady=(8, 7))
        pill = tk.Frame(inner, bg=C["primary_light"])
        pill.pack(side="left")
        tk.Label(pill, text="v%s" % config.APP_VERSION, font=config.font(9, True),
                 bg=C["primary_light"], fg=C["primary"]).pack(padx=8, pady=1)
        tk.Label(inner, text="|", font=config.font(9), bg="#FFFFFF",
                 fg="#D8E1EF").pack(side="left", padx=12)
        tk.Label(inner, text="软件作者 郗旺：感谢使用，期待您的宝贵建议。"
                            "问题反馈 QQ 2392901134",
                 font=config.font(9), bg="#FFFFFF", fg=C["text_sub"]).pack(side="left")
        tk.Frame(self.content, bg=C["border"], height=1).pack(side="top", fill="x")

    def show_page(self, key, **kwargs):
        if key not in MainShell.PAGE_CLASSES:
            return
        page = self.pages.get(key)
        if page is None:
            page = MainShell.PAGE_CLASSES[key](self.content, self.app)
            self.pages[key] = page
        if self.current is not None and self.current != key:
            self.pages[self.current].pack_forget()
        page.pack(fill="both", expand=True)
        self.current = key

        for k, item in self.nav_items.items():
            item.set_active(k == key)

        # 数据刷新 / 预设参数
        if kwargs:
            preset = getattr(page, "apply_preset", None)
            if callable(preset):
                preset(**kwargs)
        on_show = getattr(page, "on_show", None)
        if callable(on_show):
            on_show()
        elif key == "home":
            page.refresh()


def _selftest():
    """
    打包后的自检：验证 SQLCipher / cryptography 是否正常打进 exe。
    用法：体测记录.exe --selftest  → 在 exe 同目录生成 自检结果.txt
    """
    import sqlite3
    import tempfile

    lines = ["体测记录 自检结果", "版本：%s" % config.APP_VERSION]
    ok = True
    # 自检不能碰真实数据目录：临时把 DATA_DIR 指到临时文件夹
    _real_data_dir = config.DATA_DIR
    _probe_dir = os.path.join(tempfile.gettempdir(), "tice_selftest_data")
    os.makedirs(_probe_dir, exist_ok=True)
    config.DATA_DIR = _probe_dir
    try:
        return _selftest_body(lines, ok)
    finally:
        config.DATA_DIR = _real_data_dir


def _selftest_body(lines, ok):
    import sqlite3
    import tempfile
    try:
        from sqlcipher3 import dbapi2 as sc
        lines.append("SQLCipher：%s" % sc.sqlite_version)
    except Exception as exc:                       # noqa: BLE001
        ok = False
        lines.append("SQLCipher 导入失败：%s" % exc)
        sc = None
    try:
        from utils import secure
        lines.append("cryptography：可用（密钥包装成功）")
        dek, code = secure.create_vault("selftest-pass")
        lines.append("恢复码：%s" % code)
        lines.append("解锁：%s" % ("OK" if secure.unlock("selftest-pass") == dek else "FAIL"))
        ok = ok and secure.unlock("selftest-pass") == dek
    except Exception as exc:                       # noqa: BLE001
        ok = False
        lines.append("cryptography 自检失败：%s" % exc)
    if sc:
        try:
            tmp = os.path.join(tempfile.gettempdir(), "tice_selftest.db")
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(tmp + suffix)
                except OSError:
                    pass
            c = sc.connect(tmp)
            c.execute("PRAGMA key = \"x'%s'\"" % ("ab" * 32))
            c.execute("CREATE TABLE t(a TEXT)")
            c.execute("INSERT INTO t VALUES('加密正常')")
            c.commit(); c.close()
            plain = open(tmp, "rb").read(15).startswith(b"SQLite format 3")
            c = sqlite3.connect(tmp)
            try:
                c.execute("SELECT * FROM t").fetchone()
                external = "可读（异常）"
                ok = False
            except Exception:
                external = "不可读（符合预期）"
            c.close()
            c = sc.connect(tmp)
            c.execute("PRAGMA key = \"x'%s'\"" % ("ab" * 32))
            val = c.execute("SELECT a FROM t").fetchone()[0]
            c.close()
            os.remove(tmp)
            lines.append("加密写入：%s" % val)
            lines.append("明文头：%s" % plain)
            lines.append("普通工具：%s" % external)
            ok = ok and (val == "加密正常") and not plain
        except Exception as exc:                   # noqa: BLE001
            ok = False
            lines.append("加密读写自检失败：%s" % exc)
    lines.append("")
    lines.append("结果：%s" % ("全部通过" if ok else "存在失败项"))
    out = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "自检结果.txt")
    try:
        with open(out, "w", encoding="utf-8") as fp:
            fp.write("\n".join(lines))
    except OSError:
        pass
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    enable_dpi_awareness()
    config.ensure_dirs()
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
