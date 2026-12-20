#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 softwareSkycmd
# 协议：PolyForm Noncommercial License 1.0.0，详见 LICENSE。
"""
批量文件整理小工具 —— PyQt6 现代版界面

深色主题 · 卡片布局 · 圆角按钮 · 后台线程不卡界面
核心逻辑复用 core/organizer.py，行为与 GUI 版完全一致。
"""

import os
import sys

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QPalette, QIcon, QPainter
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QTabWidget,
    QTableWidget, QTableWidgetItem, QFileDialog, QMessageBox, QFrame,
    QProgressBar, QSpinBox, QSizePolicy, QAbstractItemView, QHeaderView,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import (preview_rename, preview_classify, find_duplicates,
                  preview_dedup, execute, undo)


# ---------------- 配色 ----------------
BG = "#12151c"
CARD = "#1c212b"
CARD_2 = "#232a37"
BORDER = "#313a4a"
TEXT = "#e6eaf2"
TEXT_DIM = "#93a0b5"
ACCENT = "#4f8cff"
ACCENT_HOVER = "#6ba0ff"
GREEN = "#2ecc8f"
RED = "#ff6b6b"
SHADOW = "#0b0e14"


STYLE = f"""
QMainWindow, QWidget {{ background-color: {BG}; color: {TEXT}; }}
QFrame#card {{ background-color: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#field {{ background-color: transparent; }}
QLabel#title {{ font-size: 22px; font-weight: 700; color: {TEXT}; }}
QLabel#subtitle {{ font-size: 12px; color: {TEXT_DIM}; }}
QLabel#section {{ font-size: 13px; font-weight: 600; color: {TEXT}; }}
QLabel#hint {{ font-size: 11px; color: {TEXT_DIM}; }}
QLineEdit, QComboBox, QSpinBox {{
    background-color: {CARD_2}; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 8px;
    padding: 7px 10px; font-size: 13px; min-height: 20px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QPushButton {{
    background-color: {CARD_2}; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 8px;
    padding: 8px 16px; font-size: 13px; min-height: 22px;
}}
QPushButton:hover {{ background-color: #2b3444; border-color: #44536b; }}
QPushButton#primary {{ background-color: {ACCENT}; color: #ffffff; border: 1px solid {ACCENT}; font-weight: 600; }}
QPushButton#primary:hover {{ background-color: {ACCENT_HOVER}; }}
QPushButton#danger {{ background-color: transparent; color: {RED}; border: 1px solid {RED}; }}
QPushButton#danger:hover {{ background-color: rgba(255,107,107,0.12); }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 10px; background-color: {CARD}; top: -1px; }}
QTabBar::tab {{
    background-color: transparent; color: {TEXT_DIM};
    padding: 10px 20px; font-size: 13px; border: none;
    border-bottom: 2px solid transparent; margin-right: 4px;
}}
QTabBar::tab:selected {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; font-weight: 600; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QCheckBox {{ color: {TEXT_DIM}; font-size: 12px; spacing: 6px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px;
    border: 1px solid {BORDER}; background-color: {CARD_2}; }}
QCheckBox::indicator:checked {{ background-color: {ACCENT}; border-color: {ACCENT}; }}
QTableWidget {{ background-color: {CARD}; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 10px; gridline-color: {BORDER}; font-size: 12px; }}
QHeaderView::section {{ background-color: {CARD_2}; color: {TEXT_DIM};
    border: none; border-bottom: 1px solid {BORDER}; padding: 8px; font-weight: 600; }}
QTableWidget::item {{ padding: 6px; border-bottom: 1px solid {BORDER}; }}
QTableWidget::item:selected {{ background-color: rgba(79,140,255,0.25); }}
QProgressBar {{ background-color: {CARD_2}; border: 1px solid {BORDER};
    border-radius: 8px; height: 10px; text-align: center; font-size: 10px; }}
QProgressBar::chunk {{ background-color: {ACCENT}; border-radius: 8px; }}
QScrollBar:vertical {{ background: {CARD}; width: 10px; border-radius: 5px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: #44536b; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


class Worker(QThread):
    """后台执行整理，避免界面卡死"""
    progress = pyqtSignal(int, int)
    finished = pyqtSignal(dict)

    def __init__(self, plan):
        super().__init__()
        self.plan = plan

    def run(self):
        def cb(i, total, op):
            self.progress.emit(i, total)
        result = execute(self.plan, on_progress=cb)
        self.finished.emit(result)


class UndoWorker(QThread):
    progress = pyqtSignal(int, int)
    finished = pyqtSignal(dict)

    def __init__(self, log):
        super().__init__()
        self.log = log

    def run(self):
        result = undo(self.log, on_progress=lambda i, t: self.progress.emit(i, t))
        self.finished.emit(result)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("批量文件整理小工具")
        self.setMinimumSize(900, 680)
        self.resize(980, 720)
        self.setStyleSheet(STYLE)
        self.plan = None
        self.last_log = ""

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        # 标题
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        t = QLabel("批量文件整理小工具")
        t.setObjectName("title")
        s = QLabel("拖进去，一键理顺 · 先预览后执行 · 随时可回滚 · 绝不删文件")
        s.setObjectName("subtitle")
        title_box.addWidget(t)
        title_box.addWidget(s)
        header.addLayout(title_box)
        header.addStretch()
        badge = QLabel("  零依赖 · 本地运行  ")
        badge.setObjectName("hint")
        badge.setStyleSheet(f"color:{GREEN}; border:1px solid {GREEN}; border-radius:10px; padding:6px 10px;")
        header.addWidget(badge)
        root.addLayout(header)

        # 目录选择卡片
        dir_card = QFrame()
        dir_card.setObjectName("card")
        dl = QVBoxLayout(dir_card)
        dl.setContentsMargins(16, 14, 16, 14)
        dl.setSpacing(8)
        row = QHBoxLayout()
        lab = QLabel("① 选择文件夹")
        lab.setObjectName("section")
        row.addWidget(lab)
        row.addStretch()
        dl.addLayout(row)
        pick = QHBoxLayout()
        self.dir_input = QLineEdit()
        self.dir_input.setPlaceholderText("选择要整理的文件夹…")
        pick.addWidget(self.dir_input)
        btn_browse = QPushButton("浏览…")
        btn_browse.clicked.connect(self._pick_dir)
        pick.addWidget(btn_browse)
        dl.addLayout(pick)
        root.addWidget(dir_card)

        # 功能页签卡片
        tab_card = QFrame()
        tab_card.setObjectName("card")
        tc = QVBoxLayout(tab_card)
        tc.setContentsMargins(14, 6, 14, 14)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._rename_tab(), "  批量重命名  ")
        self.tabs.addTab(self._classify_tab(), "  分类归档  ")
        self.tabs.addTab(self._dedup_tab(), "  重复文件  ")
        tc.addWidget(self.tabs)
        root.addWidget(tab_card)

        # 预览区
        prev_row = QHBoxLayout()
        pl = QLabel("预览清单（执行前请核对）")
        pl.setObjectName("section")
        prev_row.addWidget(pl)
        prev_row.addStretch()
        self.count_lbl = QLabel("尚未预览")
        self.count_lbl.setObjectName("hint")
        prev_row.addWidget(self.count_lbl)
        root.addLayout(prev_row)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["操作", "变更明细"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        root.addWidget(self.table, stretch=1)

        # 进度条
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        # 按钮栏
        bar = QHBoxLayout()
        self.btn_preview = QPushButton("预览变更")
        self.btn_preview.setObjectName("primary")
        self.btn_preview.clicked.connect(self._preview)
        self.btn_run = QPushButton("确认执行")
        self.btn_run.clicked.connect(self._run)
        self.btn_undo = QPushButton("撤销上一次")
        self.btn_undo.setObjectName("danger")
        self.btn_undo.clicked.connect(self._undo)
        bar.addWidget(self.btn_preview)
        bar.addWidget(self.btn_run)
        bar.addStretch()
        bar.addWidget(self.btn_undo)
        root.addLayout(bar)

        self.status = QLabel("就绪。选目录 → 设规则 → 预览 → 确认执行。")
        self.status.setObjectName("hint")
        root.addWidget(self.status)

    # ---------- 页签构建 ----------
    def _rename_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(18, 16, 18, 16)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(12)

        g.addWidget(QLabel("重命名方式"), 0, 0)
        self.rename_mode = QComboBox()
        self.rename_mode.addItems(["prefix 前缀/后缀", "replace 查找替换", "sequence 纯序号", "regex 正则替换"])
        g.addWidget(self.rename_mode, 0, 1, 1, 2)
        hint = QLabel("prefix=加前后缀 · replace=查找替换 · sequence=纯序号 · regex=正则替换")
        hint.setObjectName("hint")
        g.addWidget(hint, 0, 3, 1, 2)

        g.addWidget(QLabel("前缀"), 1, 0)
        self.prefix = QLineEdit()
        self.prefix.setPlaceholderText("如 IMG_")
        g.addWidget(self.prefix, 1, 1)
        g.addWidget(QLabel("后缀"), 1, 2)
        self.suffix = QLineEdit()
        self.suffix.setPlaceholderText("如 _done")
        g.addWidget(self.suffix, 1, 3)

        g.addWidget(QLabel("查找"), 2, 0)
        self.find = QLineEdit()
        g.addWidget(self.find, 2, 1)
        g.addWidget(QLabel("替换为"), 2, 2)
        self.replace = QLineEdit()
        g.addWidget(self.replace, 2, 3)

        g.addWidget(QLabel("序号起始"), 3, 0)
        self.start = QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setValue(1)
        g.addWidget(self.start, 3, 1)
        g.addWidget(QLabel("位数"), 3, 2)
        self.digits = QSpinBox()
        self.digits.setRange(1, 8)
        self.digits.setValue(3)
        g.addWidget(self.digits, 3, 3)

        self.re_recursive = QCheckBox("包含子文件夹")
        g.addWidget(self.re_recursive, 4, 1, 1, 2)
        return w

    def _classify_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(18, 16, 18, 16)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(12)

        g.addWidget(QLabel("分类方式"), 0, 0)
        self.class_by = QComboBox()
        self.class_by.addItems(["type 按文件类型", "date 按修改年月", "ext 按扩展名"])
        g.addWidget(self.class_by, 0, 1, 1, 2)
        hint = QLabel("type=图片/视频/音频等 · date=年-月 · ext=扩展名")
        hint.setObjectName("hint")
        g.addWidget(hint, 0, 3, 1, 2)

        g.addWidget(QLabel("归档到"), 1, 0)
        self.output = QLineEdit()
        self.output.setPlaceholderText("留空 = 在原文件夹内创建子目录")
        g.addWidget(self.output, 1, 1, 1, 2)
        btn = QPushButton("选择…")
        btn.clicked.connect(self._pick_output)
        g.addWidget(btn, 1, 3)

        self.cl_recursive = QCheckBox("包含子文件夹")
        g.addWidget(self.cl_recursive, 2, 1, 1, 2)
        return w

    def _dedup_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(18, 16, 18, 16)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(12)
        note = QLabel("按文件大小 + SHA-256 精确比对，重复的移入「重复文件」目录，不删任何原件。")
        note.setObjectName("hint")
        note.setWordWrap(True)
        g.addWidget(note, 0, 0, 1, 4)
        g.addWidget(QLabel("保留规则"), 1, 0)
        self.keep = QComboBox()
        self.keep.addItems(["shortest 路径最短", "oldest 修改最早"])
        g.addWidget(self.keep, 1, 1, 1, 2)
        self.du_recursive = QCheckBox("包含子文件夹")
        self.du_recursive.setChecked(True)
        g.addWidget(self.du_recursive, 2, 1, 1, 2)
        return w

    # ---------- 事件 ----------
    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d:
            self.dir_input.setText(d)
            self.status.setText(f"已选择：{d}")

    def _pick_output(self):
        d = QFileDialog.getExistingDirectory(self, "选择归档目标文件夹")
        if d:
            self.output.setText(d)

    def _mode_key(self):
        return self.rename_mode.currentText().split()[0]

    def _preview(self):
        folder = self.dir_input.text().strip()
        if not folder or not os.path.isdir(folder):
            QMessageBox.warning(self, "提示", "请先选择有效的文件夹。")
            return
        try:
            idx = self.tabs.currentIndex()
            if idx == 0:
                self.plan = preview_rename(
                    folder, mode=self._mode_key(),
                    prefix=self.prefix.text(), suffix=self.suffix.text(),
                    find=self.find.text(), replace=self.replace.text(),
                    start=self.start.value(), digits=self.digits.value(),
                    recursive=self.re_recursive.isChecked())
            elif idx == 1:
                out = self.output.text().strip() or None
                self.plan = preview_classify(
                    folder, by=self.class_by.currentText().split()[0],
                    output=out, recursive=self.cl_recursive.isChecked())
            else:
                groups = find_duplicates(folder, recursive=self.du_recursive.isChecked())
                self.plan = preview_dedup(groups, keep=self.keep.currentText().split()[0])
        except Exception as e:
            QMessageBox.critical(self, "预览失败", str(e))
            return

        self.table.setRowCount(0)
        for op in self.plan.operations:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(op.kind))
            item = QTableWidgetItem(op.detail)
            item.setForeground(QColor(GREEN))
            self.table.setItem(r, 1, item)
        for s in self.plan.skipped:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem("跳过"))
            item = QTableWidgetItem(f"{s['src']} —— {s['reason']}")
            item.setForeground(QColor(TEXT_DIM))
            self.table.setItem(r, 1, item)
        self.count_lbl.setText(f"待执行 {self.plan.count} 项 · 跳过 {len(self.plan.skipped)} 项")
        self.status.setText(self.plan.note)

    def _run(self):
        if not self.plan or self.plan.count == 0:
            QMessageBox.warning(self, "提示", "请先预览，确认有待执行的操作。")
            return
        if QMessageBox.question(
            self, "确认执行",
            f"即将执行 {self.plan.count} 项操作。\n只做重命名/移动，不删除文件，可撤销。\n\n继续？"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, self.plan.count)
        self.progress.setValue(0)
        self._set_busy(True)
        self.worker = Worker(self.plan)
        self.worker.progress.connect(lambda i, t: self.progress.setValue(i))
        self.worker.finished.connect(self._on_done)
        self.worker.start()

    def _on_done(self, result):
        self._set_busy(False)
        self.progress.setVisible(False)
        self.last_log = result["log"]
        msg = f"完成：成功 {len(result['ok'])} 项，失败 {len(result['failed'])} 项。"
        if result["log"]:
            msg += f"\n回滚日志：{result['log']}"
        self.status.setText(msg)
        if result["failed"]:
            detail = "\n".join(f"{x['op']['src']} —— {x['error']}" for x in result["failed"][:10])
            QMessageBox.warning(self, "部分失败", msg + "\n\n" + detail)
        else:
            QMessageBox.information(self, "完成", msg)
        self.plan = None
        self.table.setRowCount(0)

    def _undo(self):
        if not self.last_log or not os.path.isfile(self.last_log):
            QMessageBox.warning(self, "提示", "当前会话还没有可撤销的操作。")
            return
        if QMessageBox.question(self, "确认撤销", "将上一次整理的文件还原到原位置。继续？") != QMessageBox.StandardButton.Yes:
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self._set_busy(True)
        self.undo_worker = UndoWorker(self.last_log)
        self.undo_worker.finished.connect(self._on_undo_done)
        self.undo_worker.start()

    def _on_undo_done(self, result):
        self._set_busy(False)
        self.progress.setVisible(False)
        QMessageBox.information(self, "撤销完成", f"还原 {result['ok']} 项，失败 {len(result['failed'])} 项。")
        self.status.setText(f"已撤销：还原 {result['ok']} 项。")
        self.last_log = ""

    def _set_busy(self, busy):
        for b in (self.btn_preview, self.btn_run, self.btn_undo):
            b.setEnabled(not busy)


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 10))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
