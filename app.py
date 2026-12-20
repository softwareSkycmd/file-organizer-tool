#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 softwareSkycmd
# 协议：PolyForm Noncommercial License 1.0.0，详见 LICENSE。
"""
批量文件整理小工具 —— tkinter 备用版

零依赖（仅需 Python 标准库）。功能与 PyQt6 版一致。
先看预览，再执行，随时可回滚。不删文件，不出错。
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import (scan_files, preview_rename, preview_classify,
                  find_duplicates, preview_dedup, execute, undo)


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("批量文件整理小工具")
        self.root.geometry("860x620")
        self.root.minsize(760, 560)
        self.plan = None
        self.last_log = ""

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)

        dir_frame = ttk.LabelFrame(main, text="① 选择文件夹", padding=8)
        dir_frame.pack(fill="x", pady=(0, 8))
        self.dir_var = tk.StringVar()
        ttk.Entry(dir_frame, textvariable=self.dir_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(dir_frame, text="浏览…", command=self._pick_dir).pack(side="left")

        self.tabs = ttk.Notebook(main)
        self.tab_rename = ttk.Frame(self.tabs, padding=10)
        self.tab_classify = ttk.Frame(self.tabs, padding=10)
        self.tab_dedup = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.tab_rename, text="批量重命名")
        self.tabs.add(self.tab_classify, text="分类归档")
        self.tabs.add(self.tab_dedup, text="重复文件")
        self.tabs.pack(fill="both", expand=True, pady=(0, 8))

        self._build_rename_tab()
        self._build_classify_tab()
        self._build_dedup_tab()

        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill="x", pady=(0, 8))
        ttk.Button(btn_frame, text="预览变更", command=self._preview).pack(side="left", padx=(0, 8))
        ttk.Button(btn_frame, text="确认执行", command=self._run).pack(side="left", padx=(0, 8))
        ttk.Button(btn_frame, text="撤销上一次", command=self._undo).pack(side="left")

        self.progress = ttk.Progressbar(main, mode="determinate")
        self.progress.pack(fill="x", pady=(0, 8))

        list_frame = ttk.LabelFrame(main, text="预览清单（执行前请核对）", padding=6)
        list_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(list_frame, columns=("op", "detail"), show="headings", height=10)
        self.tree.heading("op", text="操作")
        self.tree.heading("detail", text="变更")
        self.tree.column("op", width=90, anchor="w")
        self.tree.column("detail", width=720, anchor="w")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.status = tk.StringVar(value="就绪。选目录 → 设置规则 → 预览 → 确认执行。")
        ttk.Label(main, textvariable=self.status, foreground="#555").pack(anchor="w", pady=(6, 0))

    def _build_rename_tab(self):
        f = self.tab_rename
        ttk.Label(f, text="重命名方式：").grid(row=0, column=0, sticky="w", pady=4)
        self.rename_mode = tk.StringVar(value="prefix")
        modes = ttk.Combobox(f, textvariable=self.rename_mode,
                             values=["prefix", "replace", "sequence", "regex"], state="readonly", width=16)
        modes.grid(row=0, column=1, sticky="w", pady=4)
        ttk.Label(f, text="说明：prefix=前后缀 / replace=查找替换 / sequence=纯序号 / regex=正则替换").grid(
            row=0, column=2, sticky="w", pady=4, columnspan=3)

        ttk.Label(f, text="前缀：").grid(row=1, column=0, sticky="w", pady=4)
        self.prefix_var = tk.StringVar(value="")
        ttk.Entry(f, textvariable=self.prefix_var, width=18).grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(f, text="后缀：").grid(row=1, column=2, sticky="w", pady=4)
        self.suffix_var = tk.StringVar(value="")
        ttk.Entry(f, textvariable=self.suffix_var, width=18).grid(row=1, column=3, sticky="w", pady=4)

        ttk.Label(f, text="查找：").grid(row=2, column=0, sticky="w", pady=4)
        self.find_var = tk.StringVar(value="")
        ttk.Entry(f, textvariable=self.find_var, width=18).grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(f, text="替换为：").grid(row=2, column=2, sticky="w", pady=4)
        self.replace_var = tk.StringVar(value="")
        ttk.Entry(f, textvariable=self.replace_var, width=18).grid(row=2, column=3, sticky="w", pady=4)

        ttk.Label(f, text="序号起始：").grid(row=3, column=0, sticky="w", pady=4)
        self.start_var = tk.StringVar(value="1")
        ttk.Entry(f, textvariable=self.start_var, width=8).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(f, text="位数：").grid(row=3, column=2, sticky="w", pady=4)
        self.digits_var = tk.StringVar(value="3")
        ttk.Entry(f, textvariable=self.digits_var, width=8).grid(row=3, column=3, sticky="w", pady=4)

        self.rename_recursive = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="包含子文件夹", variable=self.rename_recursive).grid(
            row=4, column=0, sticky="w", pady=4, columnspan=2)

    def _build_classify_tab(self):
        f = self.tab_classify
        ttk.Label(f, text="分类方式：").grid(row=0, column=0, sticky="w", pady=4)
        self.classify_by = tk.StringVar(value="type")
        ttk.Combobox(f, textvariable=self.classify_by,
                     values=["type", "date", "ext"], state="readonly", width=14).grid(
            row=0, column=1, sticky="w", pady=4)
        ttk.Label(f, text="type=按类型 / date=按修改年月 / ext=按扩展名").grid(
            row=0, column=2, sticky="w", pady=4, columnspan=3)

        ttk.Label(f, text="归档到（留空则原目录）：").grid(row=1, column=0, sticky="w", pady=4)
        self.output_var = tk.StringVar(value="")
        ttk.Entry(f, textvariable=self.output_var, width=34).grid(row=1, column=1, sticky="w", pady=4, columnspan=2)
        ttk.Button(f, text="选择…", command=self._pick_output).grid(row=1, column=3, sticky="w", pady=4)

        self.classify_recursive = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="包含子文件夹", variable=self.classify_recursive).grid(
            row=2, column=0, sticky="w", pady=4, columnspan=2)

    def _build_dedup_tab(self):
        f = self.tab_dedup
        ttk.Label(f, text="重复文件整理：先按大小+SHA256 精确比对，重复的移到「重复文件」子目录，不删原文件。").pack(
            anchor="w", pady=6)
        ttk.Label(f, text="保留规则：").grid(row=1, column=0, sticky="w", pady=4)
        self.keep_var = tk.StringVar(value="shortest")
        ttk.Combobox(f, textvariable=self.keep_var,
                     values=["shortest", "oldest"], state="readonly", width=14).grid(
            row=1, column=1, sticky="w", pady=4)
        ttk.Label(f, text="shortest=路径最短 / oldest=修改最早").grid(
            row=1, column=2, sticky="w", pady=4, columnspan=3)
        self.dedup_recursive = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="包含子文件夹", variable=self.dedup_recursive).grid(
            row=2, column=0, sticky="w", pady=4, columnspan=2)

    def _pick_dir(self):
        d = filedialog.askdirectory()
        if d:
            self.dir_var.set(d)
            self.status.set(f"已选择：{d}")

    def _pick_output(self):
        d = filedialog.askdirectory()
        if d:
            self.output_var.set(d)

    def _current_tab(self):
        return self.tabs.index(self.tabs.select())

    def _preview(self):
        folder = self.dir_var.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("提示", "请先选择有效的文件夹。")
            return
        try:
            tab = self._current_tab()
            if tab == 0:
                self.plan = preview_rename(
                    folder, mode=self.rename_mode.get(),
                    prefix=self.prefix_var.get(), suffix=self.suffix_var.get(),
                    find=self.find_var.get(), replace=self.replace_var.get(),
                    start=int(self.start_var.get() or 1),
                    digits=int(self.digits_var.get() or 3),
                    recursive=self.rename_recursive.get())
            elif tab == 1:
                out = self.output_var.get().strip() or None
                self.plan = preview_classify(
                    folder, by=self.classify_by.get(), output=out,
                    recursive=self.classify_recursive.get())
            else:
                groups = find_duplicates(folder, recursive=self.dedup_recursive.get())
                self.plan = preview_dedup(groups, keep=self.keep_var.get())
        except Exception as e:
            messagebox.showerror("预览失败", str(e))
            return

        self.tree.delete(*self.tree.get_children())
        for op in self.plan.operations:
            self.tree.insert("", "end", values=(op.kind, op.detail))
        for s in self.plan.skipped:
            self.tree.insert("", "end", values=("跳过", f"{s['src']} —— {s['reason']}"))
        note = self.plan.note + (" " + self.plan.operations[0].detail if self.plan.operations else "")
        self.status.set(note if self.plan.operations else (self.plan.note or "没有需要变更的文件。"))

    def _run(self):
        if not self.plan or self.plan.count == 0:
            messagebox.showwarning("提示", "请先预览，确认有待执行的操作。")
            return
        if not messagebox.askyesno("确认执行",
                                   f"即将执行 {self.plan.count} 项操作。\n只做重命名/移动，不删除文件，可撤销。\n\n继续？"):
            return
        self.progress["value"] = 0
        self.progress["maximum"] = self.plan.count

        def work():
            def cb(i, total, op):
                self.root.after(0, lambda: self.progress.configure(value=i))
            result = execute(self.plan, on_progress=cb)
            self.last_log = result["log"]

            def done():
                msg = f"完成：成功 {len(result['ok'])} 项，失败 {len(result['failed'])} 项。"
                if result["log"]:
                    msg += f"\n回滚日志：{result['log']}"
                self.status.set(msg)
                if result["failed"]:
                    detail = "\n".join(f"{x['op']['src']} —— {x['error']}" for x in result["failed"][:10])
                    messagebox.showwarning("部分失败", msg + "\n\n" + detail)
                else:
                    messagebox.showinfo("完成", msg)
                self.plan = None
                self.tree.delete(*self.tree.get_children())
            self.root.after(0, done)

        threading.Thread(target=work, daemon=True).start()

    def _undo(self):
        if not self.last_log or not os.path.isfile(self.last_log):
            messagebox.showwarning("提示", "当前会话还没有可撤销的操作。")
            return
        if not messagebox.askyesno("确认撤销", "将上一次整理的文件还原到原位置。继续？"):
            return
        try:
            result = undo(self.last_log)
            messagebox.showinfo("撤销完成",
                                f"还原 {result['ok']} 项，失败 {len(result['failed'])} 项。")
            self.status.set(f"已撤销：还原 {result['ok']} 项。")
            self.last_log = ""
        except Exception as e:
            messagebox.showerror("撤销失败", str(e))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
