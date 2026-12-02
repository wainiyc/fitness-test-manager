# -*- coding: utf-8 -*-
"""
ui/login.py —— 登录页
------------------------------------------------------------------
左侧品牌区（渐变背景 + 装饰），右侧密码登录卡片。
默认密码见 config.DEFAULT_PASSWORD，登录后可在【系统设置】修改。
"""
import os
import tkinter as tk

import config
import db
from ui import widgets as W
from utils import secure

C = config.COLORS
F = config.font


class LoginView(tk.Frame):
    def __init__(self, parent, on_success):
        super().__init__(parent, bg=C["bg"])
        self.on_success = on_success
        self.attempts = 0
        self._build()

    # ---------- 界面 ----------
    def _build(self):
        self.columnconfigure(0, weight=5, minsize=380)
        self.columnconfigure(1, weight=6)
        self.rowconfigure(0, weight=1)

        self._build_brand()
        self._build_form()

    def _build_brand(self):
        canvas = tk.Canvas(self, bg=C["sidebar"], highlightthickness=0, bd=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        self.brand_canvas = canvas

        def draw(event=None):
            """尺寸变化时合并重绘，避免最大化/还原时反复画上千条线造成拖影。"""
            if getattr(self, "_brand_after", None):
                try:
                    self.after_cancel(self._brand_after)
                except tk.TclError:
                    pass
            self._brand_after = self.after(70, _redraw)

        def _redraw():
            self._brand_after = None
            if not canvas.winfo_exists():
                return
            w = canvas.winfo_width()
            h = canvas.winfo_height()
            if (w, h) == getattr(self, "_brand_size", None):
                return
            self._brand_size = (w, h)
            canvas.delete("all")
            # 竖向渐变
            top = (0x16, 0x20, 0x3A)
            bottom = (0x1B, 0x3A, 0x8F)
            for y in range(h):
                t = y / max(h - 1, 1)
                r = int(top[0] + (bottom[0] - top[0]) * t)
                g = int(top[1] + (bottom[1] - top[1]) * t)
                b = int(top[2] + (bottom[2] - top[2]) * t)
                canvas.create_line(0, y, w, y, fill="#%02x%02x%02x" % (r, g, b))
            # 装饰圆环
            canvas.create_oval(w - 180, -120, w + 140, 200, outline="#3A5288", width=2)
            canvas.create_oval(-140, h - 260, 180, h + 60, outline="#2E4E9C", width=2)
            canvas.create_oval(w - 90, h - 160, w + 120, h + 50, outline="#4A67B5", width=2)

            cx = 56
            W.rounded_rect(canvas, cx, 64, cx + 54, 118, 16, fill="#2C6BED", outline="#2C6BED")
            canvas.create_text(cx + 27, 91, text="体", fill="white", font=F(22, True))
            canvas.create_text(cx + 70, 82, text=config.APP_NAME, anchor="w",
                               fill="white", font=F(19, True))
            canvas.create_text(cx + 70, 106, text="DATA MANAGER", anchor="w",
                               fill="#8FA6D6", font=F(8))

            base_y = int(h * 0.38)
            for i, line in enumerate(("初中学生", "体测成绩", "管理系统")):
                canvas.create_text(cx, base_y + i * 42, text=line, anchor="w",
                                   fill="white", font=F(27, True))
            canvas.create_text(cx, base_y + 150,
                               text="学生建档 · 成绩导入 · 查询统计 · 报表导出",
                               anchor="w", fill="#A9BEE6", font=F(11))

            feats = ["三年成绩对比，一查就清楚", "Excel 批量导入，自动校验纠错",
                     "整库加密存储，防范隐私信息泄露"]
            y = base_y + 194
            for text in feats:
                # 圆点与文字垂直居中：文字锚点为 y（垂直居中），点占 6px，故上下各 3px
                canvas.create_oval(cx, y - 3, cx + 6, y + 3, fill="#4C8DFF", outline="")
                canvas.create_text(cx + 18, y, text=text, anchor="w",
                                   fill="#C7D6F2", font=F(10))
                y += 30

            # 作者信息（左侧品牌区底部）
            canvas.create_text(cx, h - 62,
                               text="作者：郗旺    问题反馈 QQ：2392901134",
                               anchor="w", fill="#8FA6CE", font=F(9))
            canvas.create_text(cx, h - 40,
                               text="v%s  单机离线运行 · 数据保存在本机" % config.APP_VERSION,
                               anchor="w", fill="#6F86B8", font=F(8))

        canvas.bind("<Configure>", draw)

    def _build_form(self):
        right = tk.Frame(self, bg=C["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        card = tk.Frame(right, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["border"])
        card.place(relx=0.5, rely=0.5, anchor="center", width=440, height=506)

        inner = tk.Frame(card, bg=C["card"])
        inner.pack(fill="both", expand=True, padx=34, pady=(28, 22))

        W.label(inner, "欢迎回来", size=20, bold=True, bg=C["card"]).pack(anchor="w")
        W.label(inner, "请输入管理密码进入系统", size=10, color=C["text_mute"],
                bg=C["card"]).pack(anchor="w", pady=(6, 24))

        W.label(inner, "管理密码", size=10, bold=True, color=C["text_sub"],
                bg=C["card"]).pack(anchor="w")
        box = tk.Frame(inner, bg=C["white"], highlightthickness=1,
                       highlightbackground=C["border"], highlightcolor=C["primary"])
        box.pack(fill="x", pady=(8, 0))

        self.pwd_var = tk.StringVar()
        self.entry = tk.Entry(box, textvariable=self.pwd_var, show="●", font=F(12),
                              bg=C["white"], fg=C["text"], relief="flat", bd=0,
                              insertbackground=C["text"])
        self.entry.pack(side="left", fill="x", expand=True, padx=12, ipady=9)
        self.entry.bind("<Return>", lambda e: self._login())
        self.entry.focus_set()

        self.show_var = tk.BooleanVar(value=False)
        self.toggle = tk.Label(box, text="显示", font=F(9), bg=C["white"],
                               fg=C["text_mute"], cursor="hand2")
        self.toggle.pack(side="right", padx=(6, 12))
        self.toggle.bind("<Button-1>", lambda e: self._toggle_pwd())

        self.msg = tk.Label(inner, text="", font=F(9), bg=C["card"], fg=C["danger"],
                            anchor="w")
        self.msg.pack(fill="x", pady=(8, 0))

        self.login_btn = W.make_button(inner, "登 录", self._login, kind="primary",
                                      size=11, pady=10)
        self.login_btn.pack(fill="x", pady=(14, 0))

        self.hint = W.label(inner, "", size=9, color=C["text_mute"], bg=C["card"])
        self.hint.pack(anchor="w", pady=(18, 0))
        self._refresh_hint()

        link = tk.Label(inner, text="忘记登录密码？用恢复码解锁", font=F(9),
                        bg=C["card"], fg=C["primary"], cursor="hand2")
        link.pack(anchor="w", pady=(10, 0))

        # ---- 安全说明（加密存储） ----
        sec = tk.Frame(inner, bg="#F2F7FF", highlightthickness=1,
                       highlightbackground="#D6E4FF")
        sec.pack(fill="x", pady=(16, 0))
        sec_head = tk.Frame(sec, bg="#F2F7FF")
        sec_head.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(sec_head, text="◆", font=F(9), bg="#F2F7FF",
                 fg=C["primary"]).pack(side="left")
        tk.Label(sec_head, text="成绩数据已加密存储", font=F(10, True), bg="#F2F7FF",
                 fg=C["primary"]).pack(side="left", padx=6)
        tk.Label(sec, text="整库加密，成绩、身份证号、备注在硬盘上均为密文；"
                          "最高级别保证数据安全。",
                 font=F(9), bg="#F2F7FF", fg=C["text_sub"], justify="left",
                 wraplength=336, anchor="w").pack(fill="x", padx=12, pady=(4, 10))
        link.bind("<Button-1>", lambda e: self._recover())

    # ---------- 逻辑 ----------
    def _toggle_pwd(self):
        self.show_var.set(not self.show_var.get())
        self.entry.configure(show="" if self.show_var.get() else "●")
        self.toggle.configure(text="隐藏" if self.show_var.get() else "显示",
                              fg=C["primary"] if self.show_var.get() else C["text_mute"])

    def _refresh_hint(self):
        """按当前状态给出提示（首次使用 / 老库待加密 / 已加密）。"""
        try:
            if not secure.vault_exists():
                if os.path.isfile(config.DB_PATH) and not db.is_encrypted_file():
                    text = "检测到未加密的旧数据库，登录后将自动加密（首次会稍慢）"
                else:
                    text = "首次使用默认密码：%s（登录后请到【系统设置】修改）" \
                        % config.DEFAULT_PASSWORD
            else:
                text = "数据库已加密存储，请输入登录密码解锁"
        except Exception:
            text = "数据库已加密存储"
        self.hint.configure(text=text)

    def _login(self):
        pwd = self.pwd_var.get().strip()
        if not pwd:
            self.msg.configure(text="请输入密码")
            self.entry.focus_set()
            return
        try:
            ok = self._unlock(pwd)
        except Exception as exc:                      # noqa: BLE001 统一提示
            self.msg.configure(text="打开数据库失败：%s" % exc)
            return
        if ok:
            self.on_success()
            return
        self.attempts += 1
        tip = "密码不正确，请重试"
        if self.attempts >= 3:
            tip = ("密码不正确（已连续错误 %d 次）。忘记密码可点下方「用恢复码解锁」。"
                   % self.attempts)
        self.msg.configure(text=tip)
        self.pwd_var.set("")
        self.entry.focus_set()
        try:
            self.bell()
        except tk.TclError:
            pass

    def _unlock(self, pwd: str) -> bool:
        """按四种情形处理：已加密 / 旧明文库 / 全新安装 / 密钥文件缺失。"""
        if secure.vault_exists():
            dek = secure.unlock(pwd)
            if not dek:
                return False
            db.set_db_key(dek)
            db.init_db()
            return True

        # 没有 vault：旧明文库 或 全新安装
        if os.path.isfile(config.DB_PATH) and db.is_encrypted_file(config.DB_PATH):
            # 加密库却没有密钥文件（vault.json 被删）→ 只能靠恢复码或备份
            self.msg.configure(text="找不到密钥文件 data\\vault.json，无法解密数据库；"
                                    "请用备份恢复或联系管理员")
            return False

        if os.path.isfile(config.DB_PATH):
            # 旧明文库：先按历史密码校验，再加密迁移
            if not db.verify_plaintext_password(pwd):
                return False
            dek, code = secure.create_vault(pwd)
            db.set_db_key(dek)
            report = db.migrate_to_encrypted(dek)
            db.init_db()
            W.show_recovery_code(
                self, code, title="数据库已加密",
                message="现有数据库已整体加密，原明文文件与明文备份已清理。\n"
                        "忘记登录密码时，可用这串恢复码解锁，请抄下来离线保存：")
            _ = report
            return True

        # 全新安装：用输入的密码直接建库（默认 123456）
        dek, code = secure.create_vault(pwd)
        db.set_db_key(dek)
        db.init_db()
        db.set_setting("password_hash", db.hash_password(pwd))
        W.show_recovery_code(
            self, code, title="已创建加密数据库",
            message="数据库已用 SQLCipher 加密。忘记登录密码时，可用这串恢复码解锁，"
                    "请抄下来离线保存：")
        return True

    def _recover(self):
        """用恢复码解锁：解出密钥后要求设置新的登录密码。"""
        if not secure.vault_exists():
            self.msg.configure(text="本机还没有加密数据库，无需恢复")
            return
        dlg = RecoverDialog(self, on_done=self._after_recover)
        self.wait_window(dlg)

    def _after_recover(self, dek_hex):
        new_pwd = W.ask_new_password(
            self, title="设置新的登录密码",
            message="恢复码验证通过。请设置新的登录密码（至少 6 位）：")
        if not new_pwd:
            return
        secure.change_login_password(dek_hex, new_pwd)
        db.set_db_key(dek_hex)
        db.init_db()
        db.set_setting("password_hash", db.hash_password(new_pwd))
        W.toast(self, "登录密码已重设，正在进入系统")
        self.on_success()


class RecoverDialog(tk.Toplevel):
    """输入恢复码。"""

    def __init__(self, parent, on_done):
        super().__init__(parent)
        self.on_done = on_done
        self.title("用恢复码解锁")
        self.configure(bg=C["card"])
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.grab_set()

        body = tk.Frame(self, bg=C["card"])
        body.pack(fill="both", expand=True, padx=26, pady=22)
        W.label(body, "输入恢复码", size=13, bold=True, bg=C["card"]).pack(anchor="w")
        W.label(body, "格式类似 A1B2-C3D4-E5F6-G7H8-I9J0-K1L2（横线可有可无）",
                size=9, color=C["text_mute"], bg=C["card"]).pack(anchor="w", pady=(6, 12))
        self.var = tk.StringVar()
        entry = W.make_entry(body, self.var, width=30, size=11)
        entry.pack(fill="x", ipady=7)
        entry.focus_set()
        entry.bind("<Return>", lambda e: self._ok())
        self.tip = tk.Label(body, text="", font=F(9), bg=C["card"], fg=C["danger"])
        self.tip.pack(anchor="w", pady=(6, 0))

        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))
        W.make_button(row, "解锁", self._ok, kind="primary").pack(side="right")
        W.make_button(row, "取消", self.destroy, kind="secondary").pack(side="right", padx=8)

        self.update_idletasks()
        pw = parent.winfo_toplevel()
        x = pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2
        y = pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    def _ok(self):
        dek = secure.unlock_with_recovery(self.var.get())
        if not dek:
            self.tip.configure(text="恢复码不正确")
            self.var.set("")
            return
        self.destroy()
        self.on_done(dek)
