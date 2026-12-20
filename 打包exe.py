#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 softwareSkycmd
# 协议：PolyForm Noncommercial License 1.0.0，详见 LICENSE。
"""一键重新打包 exe。需先安装 pyinstaller 与 pyqt6。"""

import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "批量文件整理小工具",
        "--add-data", "core;core",
        "app_qt.py",
    ]
    print("执行打包：" + " ".join(cmd))
    subprocess.run(cmd, cwd=HERE, check=True)
    exe = os.path.join(HERE, "dist", "批量文件整理小工具.exe")
    if os.path.exists(exe):
        size = os.path.getsize(exe) / 1024 / 1024
        print(f"\n打包完成：{exe}  ({size:.1f} MB)")
    else:
        print("\n打包似乎失败，未找到 exe。", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
