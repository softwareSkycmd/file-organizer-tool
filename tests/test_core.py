# Copyright (c) 2026 softwareSkycmd
# 协议：PolyForm Noncommercial License 1.0.0，详见 LICENSE。
"""核心逻辑自测：只依赖标准库，python tests/test_core.py 直接跑。"""
import os
import sys
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import (preview_rename, preview_classify, find_duplicates,
                  preview_dedup, execute, undo)

PASS = 0
FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {extra}")


def make_files(root, names):
    for n in names:
        (Path(root) / n).write_bytes(b"x" * 10)


def test_rename():
    print("\n[1] 重命名")
    with tempfile.TemporaryDirectory() as d:
        make_files(d, ["a.jpg", "b.jpg", "c.txt"])
        plan = preview_rename(d, mode="prefix", prefix="IMG_")
        check("生成3个重命名操作", plan.count == 3, f"got {plan.count}")
        r = execute(plan)
        check("执行成功3项", len(r["ok"]) == 3)
        check("前缀生效", (Path(d) / "IMG_a.jpg").exists())
        check("有回滚日志", bool(r["log"]))
        u = undo(r["log"])
        check("回滚成功", u["ok"] == 3, str(u))
        check("原文件还原", (Path(d) / "a.jpg").exists() and (Path(d) / "b.jpg").exists())
        plan2 = preview_rename(d, mode="sequence", prefix="P", digits=2)
        execute(plan2)
        names = sorted(p.name for p in Path(d).iterdir() if not p.name.startswith("."))
        check("序号命名 P01/P02/P03", "P01.jpg" in names and "P03.txt" in names, str(names))


def test_conflict_no_overwrite():
    print("\n[2] 冲突保护：绝不覆盖已有文件")
    with tempfile.TemporaryDirectory() as d:
        make_files(d, ["a.jpg", "IMG_a.jpg"])
        plan = preview_rename(d, mode="prefix", prefix="IMG_")
        targets = [Path(o.dst).name for o in plan.operations]
        check("自动改名避开冲突", "IMG_a_1.jpg" in targets, str(targets))
        r = execute(plan)
        check("执行无失败", len(r["failed"]) == 0, str(r["failed"]))
        check("冲突目标自动避让", (Path(d) / "IMG_a_1.jpg").exists())
        remaining = [p for p in Path(d).iterdir() if not p.name.startswith(".")]
        check("两个文件内容都完好无覆盖",
              len(remaining) == 2 and all(p.read_bytes() == b"x" * 10 for p in remaining),
              str([p.name for p in remaining]))


def test_classify():
    print("\n[3] 分类归档")
    with tempfile.TemporaryDirectory() as d:
        make_files(d, ["1.jpg", "2.mp3", "3.pdf", "4.zip"])
        out = Path(d) / "归档"
        plan = preview_classify(d, by="type", output=out)
        check("生成4个移动操作", plan.count == 4, f"got {plan.count}")
        r = execute(plan)
        check("执行成功", len(r["ok"]) == 4)
        check("图片归类正确", (out / "图片" / "1.jpg").exists())
        check("音频归类正确", (out / "音频" / "2.mp3").exists())
        check("文档归类正确", (out / "文档" / "3.pdf").exists())
        check("压缩包归类正确", (out / "压缩包" / "4.zip").exists())


def test_duplicates():
    print("\n[4] 重复文件识别")
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "a.bin").write_bytes(b"same" * 100)
        (Path(d) / "b.bin").write_bytes(b"same" * 100)
        (Path(d) / "c.bin").write_bytes(b"diff" * 100)
        groups = find_duplicates(d)
        check("识别出1组重复", len(groups) == 1, str(groups))
        plan = preview_dedup(groups)
        check("移动1个重复文件", plan.count == 1, f"got {plan.count}")
        r = execute(plan)
        check("执行成功", len(r["ok"]) == 1)
        check("重复文件进入子目录", len(list((Path(d) / "重复文件").glob("*"))) == 1)
        check("保留了一个原件", (Path(d) / "a.bin").exists() or (Path(d) / "b.bin").exists())


def test_no_delete():
    print("\n[5] 安全性：任何操作都不删除文件")
    with tempfile.TemporaryDirectory() as d:
        make_files(d, ["x.txt", "y.txt"])
        before = len(list(Path(d).glob("*")))
        plan = preview_rename(d, mode="sequence", prefix="N")
        execute(plan)
        after = [p for p in Path(d).iterdir() if not p.name.startswith(".")]
        check("文件总数不变", len(after) == before, f"{before}->{len(after)}")


if __name__ == "__main__":
    print("=" * 40)
    print("批量文件整理小工具 - 自测")
    print("=" * 40)
    test_rename()
    test_conflict_no_overwrite()
    test_classify()
    test_duplicates()
    test_no_delete()
    print("\n" + "=" * 40)
    print(f"结果：通过 {PASS}，失败 {FAIL}")
    print("=" * 40)
    sys.exit(1 if FAIL else 0)
