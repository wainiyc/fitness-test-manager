# -*- coding: utf-8 -*-
"""
ui/settings.py —— 系统设置
------------------------------------------------------------------
* 修改登录密码
* 一键备份 / 备份列表 / 一键恢复（高危，二次确认）
* 数据与导出目录快捷打开、系统信息
"""
import os
import tkinter as tk
from tkinter import messagebox

import config
import db
from ui import widgets as W
from utils import helpers, secure

C = config.COLORS
F = config.font


class SettingsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._backups = []
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _build(self):
        scroll = W.ScrollFrame(self, bg=C["bg"])
        scroll.pack(fill="both", expand=True)
        wrap = tk.Frame(scroll.inner, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=24, pady=18)

        W.SectionHeader(wrap, "系统设置", "密码、备份恢复与数据目录管理",
                        bg=C["bg"]).pack(fill="x")

        cols = tk.Frame(wrap, bg=C["bg"])
        cols.pack(fill="both", expand=True, pady=(14, 0))
        cols.columnconfigure(0, weight=1, uniform="s")
        cols.columnconfigure(1, weight=1, uniform="s")

        # 左：修改密码
        pwd_card = W.Card(cols, padding=20)
        pwd_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=6)
        W.label(pwd_card.body, "修改登录密码", size=13, bold=True).pack(anchor="w")
        W.label(pwd_card.body, "登录密码用于解锁加密数据库；忘记时可用恢复码重设。",
                size=9, color=C["text_mute"], wraplength=380,
                justify="left").pack(anchor="w", pady=(4, 14))

        self.old_var = tk.StringVar()
        self.new_var = tk.StringVar()
        self.new2_var = tk.StringVar()
        for text, var, show in (("当前密码", self.old_var, "●"),
                                ("新密码", self.new_var, "●"),
                                ("确认新密码", self.new2_var, "●")):
            row = tk.Frame(pwd_card.body, bg=C["card"])
            row.pack(fill="x", pady=5)
            tk.Label(row, text=text, font=F(10), bg=C["card"], fg=C["text_sub"],
                     width=11, anchor="w").pack(side="left")
            W.make_entry(row, var, width=22, show=show).pack(side="left", fill="x",
                                                             expand=True, ipady=6)
        self.pwd_tip = W.label(pwd_card.body, "", size=9, color=C["danger"], bg=C["card"])
        self.pwd_tip.pack(anchor="w", pady=(8, 0))
        W.make_button(pwd_card.body, "保存新密码", self._change_pwd, kind="primary",
                      size=10, pady=8).pack(fill="x", pady=(10, 0))

        W.hline(pwd_card.body, pady=(16, 12))
        W.label(pwd_card.body, "二次密码", size=13, bold=True).pack(anchor="w")
        W.label(pwd_card.body, "改成绩、删除、覆盖更新等危险操作需要二次密码，"
                               "与登录密码不同。", size=9, color=C["text_mute"],
                wraplength=380, justify="left").pack(anchor="w", pady=(4, 10))
        self.op_tip = W.label(pwd_card.body, "", size=9, color=C["text_mute"],
                              bg=C["card"])
        self.op_tip.pack(anchor="w", pady=(0, 8))
        self._refresh_op_state()
        row_op = tk.Frame(pwd_card.body, bg=C["card"])
        row_op.pack(fill="x")
        W.make_button(row_op, "设置/修改二次密码", self._change_op, kind="secondary",
                      size=10, pady=7).pack(side="left")
        W.make_button(row_op, "重新生成恢复码", self._regen_recovery, kind="ghost",
                      size=10, pady=7).pack(side="left", padx=8)

        # 右：数据信息
        info_card = W.Card(cols, padding=20)
        info_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=6)
        W.label(info_card.body, "数据与目录", size=13, bold=True).pack(anchor="w")
        W.label(info_card.body, "所有数据都保存在本机，不联网、不上传。", size=9,
                color=C["text_mute"]).pack(anchor="w", pady=(4, 14))

        self.info_box = tk.Frame(info_card.body, bg="#F7F9FD", highlightthickness=1,
                                 highlightbackground=C["border"])
        self.info_box.pack(fill="x")
        self.info_labels = {}
        for key in ("数据目录", "数据库", "加密状态", "数据库大小", "备份数量", "导出目录"):
            row = tk.Frame(self.info_box, bg="#F7F9FD")
            row.pack(fill="x", padx=14, pady=7)
            tk.Label(row, text=key, font=F(9), bg="#F7F9FD", fg=C["text_mute"],
                     width=10, anchor="w").pack(side="left")
            val = tk.Label(row, text="—", font=F(9), bg="#F7F9FD", fg=C["text"],
                           anchor="w", justify="left")
            val.pack(side="left", fill="x", expand=True)
            self.info_labels[key] = val

        btns = tk.Frame(info_card.body, bg=C["card"])
        btns.pack(fill="x", pady=(14, 0))
        W.make_button(btns, "打开数据目录", lambda: helpers.open_in_explorer(config.APP_DIR),
                      kind="ghost", size=9, pady=6).pack(side="left")
        W.make_button(btns, "打开导出目录", lambda: helpers.open_in_explorer(config.EXPORT_DIR),
                      kind="ghost", size=9, pady=6).pack(side="left", padx=8)
        W.make_button(btns, "打开备份目录", lambda: helpers.open_in_explorer(config.BACKUP_DIR),
                      kind="ghost", size=9, pady=6).pack(side="left")

        # 备份恢复（整行）
        backup_card = W.Card(wrap, padding=20)
        backup_card.pack(fill="x", pady=(12, 6))
        head = tk.Frame(backup_card.body, bg=C["card"])
        head.pack(fill="x")
        W.label(head, "备份与恢复", size=13, bold=True).pack(side="left")
        W.make_button(head, "立即备份", self._backup_now, kind="primary", size=10,
                      pady=7).pack(side="right")
        W.make_button(head, "恢复选中备份", self._restore_selected, kind="danger",
                      size=10, pady=7).pack(side="right", padx=8)

        W.label(backup_card.body,
                "数据库位于 data 目录，与程序分开放置；每次启动自动备份到 data\\backup。"
                "恢复会用备份覆盖当前数据库，操作不可撤销。",
                size=9, color=C["text_mute"]).pack(anchor="w", pady=(6, 10))

        self.table = W.DataTable(backup_card.body, [
            ("file", "备份文件", 320, "w"),
            ("time", "备份时间", 170, "center"),
            ("size", "大小(KB)", 100, "center"),
        ], height=7)
        self.table.pack(fill="x")

    # ---------- 逻辑 ----------
    def refresh(self):
        self._refresh_info()
        self._refresh_backups()

    def _refresh_info(self):
        size = "—"
        if os.path.exists(config.DB_PATH):
            size = "%.1f MB" % (os.path.getsize(config.DB_PATH) / 1024.0 / 1024.0)
        self.info_labels["数据目录"].configure(text=config.DATA_DIR)
        self.info_labels["数据库"].configure(text=config.DB_PATH)
        self.info_labels["数据库大小"].configure(text=size)
        encrypted = db.is_encrypted_file()
        self.info_labels["加密状态"].configure(
            text="已加密（SQLCipher）" if encrypted else "未加密",
            fg=config.COLORS["success"] if encrypted else config.COLORS["warning"])
        self.info_labels["备份数量"].configure(text="%d 份" % len(db.list_backups()))
        self.info_labels["导出目录"].configure(text=config.EXPORT_DIR)

    def _refresh_backups(self):
        self._backups = db.list_backups()
        data = [(b[3], [b[0], b[2], b[1]]) for b in self._backups]
        self.table.set_rows(data, empty_text="还没有备份文件")

    def _change_pwd(self):
        old, new, new2 = self.old_var.get(), self.new_var.get(), self.new2_var.get()
        if not old or not new or not new2:
            self.pwd_tip.configure(text="请完整填写三个输入框")
            return
        if not secure.unlock(old):
            self.pwd_tip.configure(text="当前密码不正确")
            return
        if len(new) < 6:
            self.pwd_tip.configure(text="新密码至少 6 位")
            return
        if new != new2:
            self.pwd_tip.configure(text="两次输入的新密码不一致")
            return
        try:
            dek = db.get_db_key() or secure.unlock(old)
            secure.change_login_password(dek, new)
            db.set_setting("password_hash", db.hash_password(new))
        except Exception as exc:
            messagebox.showerror("修改失败", str(exc), parent=self)
            return
        self.pwd_tip.configure(text="")
        self.old_var.set("")
        self.new_var.set("")
        self.new2_var.set("")
        W.toast(self, "密码已修改，下次登录请使用新密码")

    def _refresh_op_state(self):
        try:
            if db.has_op_password():
                self.op_tip.configure(text="已设置二次密码", fg=C["success"])
            else:
                self.op_tip.configure(text="尚未设置二次密码（首次危险操作时会引导设置）",
                                      fg=C["warning"])
        except Exception:
            pass

    def _change_op(self):
        import db as _db
        from ui import widgets as _W
        if _db.has_op_password():
            if not _W.ask_op(self, "修改二次密码", "请先输入当前的二次密码："):
                return
        new = _W.ask_new_password(
            self, title="设置二次密码",
            message="二次密码用于改成绩、删除等危险操作，请与登录密码不同（至少 6 位）：")
        if not new:
            return
        _db.set_op_password(new)
        self._refresh_op_state()
        _W.toast(self, "二次密码已更新")

    def _regen_recovery(self):
        from ui import widgets as _W
        dek = db.get_db_key()
        if not dek:
            messagebox.showerror("无法生成", "当前会话没有数据库密钥，请重新登录后再试。",
                                 parent=self)
            return
        if not _W.ask_op(self, "重新生成恢复码", "重新生成后旧恢复码立即失效，请输入二次密码："):
            return
        code = secure.regenerate_recovery(dek)
        _W.show_recovery_code(
            self, code, title="新的恢复码",
            message="恢复码已重新生成，旧码已失效。请把新的这串抄下来离线保存：")
        W.toast(self, "恢复码已更新")

    def _backup_now(self):
        try:
            path = db.backup_db("manual")
        except Exception as exc:
            messagebox.showerror("备份失败", str(exc), parent=self)
            return
        self._refresh_info()
        self._refresh_backups()
        W.toast(self, "备份成功：%s" % os.path.basename(path))

    def _restore_selected(self):
        iid = self.table.selected_iid()
        if not iid:
            messagebox.showinfo("提示", "请先在列表中选择一个备份文件。", parent=self)
            return
        path = iid
        if not W.double_confirm(
                self, "恢复数据库",
                "即将用备份文件覆盖当前数据库：\n%s\n\n"
                "当前所有学生和成绩数据都会被替换为备份中的数据！\n"
                "（系统会先自动备份当前数据库）" % os.path.basename(path),
                word="恢复数据"):
            return
        try:
            db.restore_db(path)
        except Exception as exc:
            messagebox.showerror("恢复失败", str(exc), parent=self)
            return
        self.app.reload_after_restore()
        self.refresh()
        messagebox.showinfo("恢复完成",
                            "数据已恢复到所选备份。\n\n界面数据已重新加载。", parent=self)

    def _format_size(self, kb):
        return "%.1f" % kb
