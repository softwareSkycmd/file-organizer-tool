# Copyright (c) 2026 softwareSkycmd
# 协议：PolyForm Noncommercial License 1.0.0，详见 LICENSE。
"""
批量文件整理核心逻辑 —— 零第三方依赖，纯标准库。

设计原则（好用不出错）：
1. 所有操作先"预览"生成操作清单，确认后才真正执行；
2. 每一步操作都写入日志，支持一键回滚（undo）；
3. 目标冲突检测：目标已存在则跳过，绝不静默覆盖；
4. 不删除任何文件，只做 rename / move；
5. 所有路径基于用户选定目录，不越界。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Callable

LOG_VERSION = 1
LOG_PREFIX = ".fileorganizer_log_"


@dataclass
class Operation:
    kind: str          # "rename" | "move"
    src: str           # 绝对路径
    dst: str           # 绝对路径
    detail: str = ""   # 人可读说明

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Plan:
    operations: list[Operation]
    skipped: list[dict]
    note: str = ""

    @property
    def count(self) -> int:
        return len(self.operations)


def _safe_target(dst: Path, taken: set[str]) -> Path:
    """若目标重名，自动追加 _1/_2，保证不覆盖任何已有文件。"""
    candidate = dst
    i = 1
    while str(candidate).lower() in taken or candidate.exists():
        candidate = dst.with_name(f"{dst.stem}_{i}{dst.suffix}")
        i += 1
    taken.add(str(candidate).lower())
    return candidate


def scan_files(folder: str | Path, recursive: bool = False) -> list[Path]:
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f"不是有效目录：{folder}")
    if recursive:
        files = [p for p in folder.rglob("*") if p.is_file()]
    else:
        files = [p for p in folder.iterdir() if p.is_file()]
    # 排除本工具自身的回滚日志，避免把日志当普通文件整理
    files = [p for p in files if not p.name.startswith(LOG_PREFIX)]
    return sorted(files, key=lambda p: str(p).lower())


# ---------------- 重命名 ----------------

def preview_rename(
    folder: str | Path,
    mode: str,               # "prefix" | "replace" | "sequence" | "regex"
    prefix: str = "",
    suffix: str = "",
    find: str = "",
    replace: str = "",
    start: int = 1,
    digits: int = 3,
    recursive: bool = False,
) -> Plan:
    files = scan_files(folder, recursive)
    taken: set[str] = {str(p).lower() for p in files}
    ops: list[Operation] = []
    skipped: list[dict] = []
    seq = start

    for p in files:
        name = p.stem
        ext = p.suffix
        if mode == "prefix":
            new_stem = f"{prefix}{name}{suffix}"
        elif mode == "replace":
            if not find:
                new_stem = name
            else:
                new_stem = name.replace(find, replace)
        elif mode == "sequence":
            new_stem = f"{prefix}{seq:0{digits}d}{suffix}"
            seq += 1
        elif mode == "regex":
            try:
                new_stem = re.sub(find, replace, name) if find else name
            except re.error as e:
                return Plan([], [{"src": str(p), "reason": f"正则错误：{e}"}],
                            note="正则表达式无效，请用 Python 正则语法。")
        else:
            return Plan([], [], note=f"未知模式：{mode}")

        if new_stem == name:
            skipped.append({"src": str(p), "reason": "名称无变化"})
            continue
        if not new_stem or new_stem in (".", "..") or "/" in new_stem or "\\" in new_stem:
            skipped.append({"src": str(p), "reason": "生成的文件名非法"})
            continue

        target = _safe_target(p.with_name(new_stem + ext), taken)
        if target == p:
            skipped.append({"src": str(p), "reason": "目标与源相同"})
            continue
        ops.append(Operation("rename", str(p), str(target), f"{p.name} → {target.name}"))

    return Plan(ops, skipped, note=f"共扫描 {len(files)} 个文件，可重命名 {len(ops)} 个。")


# ---------------- 分类归档 ----------------

TYPE_MAP = {
    "图片": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".svg"},
    "视频": {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".ts"},
    "音频": {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".wma"},
    "文档": {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".pdf", ".txt", ".md", ".csv", ".rtf"},
    "压缩包": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "程序": {".exe", ".msi", ".apk", ".dmg", ".iso", ".bat", ".ps1", ".sh"},
}


def preview_classify(
    folder: str | Path,
    by: str = "type",          # "type" | "date" | "ext"
    output: str | Path | None = None,
    recursive: bool = False,
) -> Plan:
    folder = Path(folder)
    out_root = Path(output) if output else folder
    files = scan_files(folder, recursive)
    ops: list[Operation] = []
    skipped: list[dict] = []
    taken: set[str] = set()
    date_fmt = "%Y-%m" if by == "date" else "%Y"

    for p in files:
        # 已经在输出目录里的文件不再搬动，避免自我嵌套
        if out_root != folder and out_root in p.parents:
            skipped.append({"src": str(p), "reason": "已在归档目录中"})
            continue

        if by == "type":
            ext = p.suffix.lower()
            group = "其他"
            for g, exts in TYPE_MAP.items():
                if ext in exts:
                    group = g
                    break
            sub = group
        elif by == "date":
            mtime = datetime.fromtimestamp(p.stat().st_mtime)
            sub = mtime.strftime(date_fmt)
        elif by == "ext":
            sub = (p.suffix.lower().lstrip(".") or "无扩展名")
        else:
            return Plan([], [], note=f"未知分类方式：{by}")

        dest_dir = out_root / sub
        target = _safe_target(dest_dir / p.name, taken)
        if target.resolve() == p.resolve():
            skipped.append({"src": str(p), "reason": "目标与源相同"})
            continue
        ops.append(Operation("move", str(p), str(target), f"{p.name} → {sub}/"))

    return Plan(ops, skipped, note=f"按 {by} 分类：{len(ops)} 个待归档，{len(skipped)} 个跳过。")


# ---------------- 重复文件识别 ----------------

def _hash_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def find_duplicates(folder: str | Path, recursive: bool = False) -> dict[str, list[str]]:
    """返回 {hash: [文件路径...]}，只包含 2 个及以上文件的组。"""
    files = scan_files(folder, recursive)
    by_size: dict[int, list[Path]] = {}
    for p in files:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        by_size.setdefault(size, []).append(p)

    result: dict[str, list[str]] = {}
    for size, group in by_size.items():
        if len(group) < 2 or size == 0:
            continue
        by_hash: dict[str, list[Path]] = {}
        for p in group:
            try:
                key = _hash_file(p)
            except OSError:
                continue
            by_hash.setdefault(key, []).append(p)
        for key, paths in by_hash.items():
            if len(paths) >= 2:
                result[key] = [str(x) for x in paths]
    return result


def preview_dedup(groups: dict[str, list[str]], keep: str = "shortest") -> Plan:
    """
    生成去重移动清单：每组保留一个，其余移到「重复文件」子目录。
    不删除任何文件。keep: shortest(路径最短) | oldest(最早修改)
    """
    ops: list[Operation] = []
    skipped: list[dict] = []
    taken: set[str] = set()
    for key, paths in groups.items():
        if len(paths) < 2:
            continue
        ps = [Path(x) for x in paths]
        if keep == "oldest":
            keeper = min(ps, key=lambda p: p.stat().st_mtime)
        else:
            keeper = min(ps, key=lambda p: (len(str(p)), str(p)))
        root = keeper.parent
        dup_dir = root / "重复文件"
        for p in ps:
            if p == keeper:
                continue
            target = _safe_target(dup_dir / p.name, taken)
            ops.append(Operation("move", str(p), str(target), f"{p.name} → 重复文件/"))
    return Plan(ops, skipped, note=f"识别 {len(groups)} 组重复，保留每组一个，其余移入「重复文件」。")


# ---------------- 执行与回滚 ----------------

def execute(plan: Plan, on_progress: Callable[[int, int, Operation], None] | None = None) -> dict:
    """执行操作清单，并写回滚日志。返回 {"ok", "failed", "log"}。"""
    if not plan.operations:
        return {"ok": [], "failed": [], "log": ""}

    root = Path(plan.operations[0].src).parent
    log_path = root / f"{LOG_PREFIX}{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    done: list[Operation] = []
    failed: list[dict] = []
    total = len(plan.operations)

    for idx, op in enumerate(plan.operations, 1):
        src, dst = Path(op.src), Path(op.dst)
        try:
            if not src.exists():
                raise FileNotFoundError(f"源文件不存在：{src}")
            if dst.exists():
                raise FileExistsError(f"目标已存在，跳过：{dst}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            if op.kind == "rename":
                src.rename(dst)
            elif op.kind == "move":
                shutil.move(str(src), str(dst))
            else:
                raise ValueError(f"未知操作类型：{op.kind}")
            done.append(op)
        except Exception as e:
            failed.append({"op": op.to_dict(), "error": str(e)})
        if on_progress:
            on_progress(idx, total, op)

    payload = {
        "version": LOG_VERSION,
        "created": datetime.now().isoformat(timespec="seconds"),
        "operations": [o.to_dict() for o in done],
    }
    try:
        log_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        log_str = str(log_path)
    except Exception:
        log_str = ""

    return {"ok": done, "failed": failed, "log": log_str}


def undo(log_path: str | Path, on_progress: Callable[[int, int], None] | None = None) -> dict:
    """根据日志反向还原，返回成功/失败统计。"""
    log_path = Path(log_path)
    data = json.loads(log_path.read_text(encoding="utf-8"))
    ops = data.get("operations", [])
    ok, failed = 0, []
    for idx, item in enumerate(reversed(ops), 1):
        src, dst = Path(item["src"]), Path(item["dst"])
        try:
            if not dst.exists():
                raise FileNotFoundError(f"找不到待还原文件：{dst}")
            if src.exists():
                raise FileExistsError(f"原位置已被占用：{src}")
            src.parent.mkdir(parents=True, exist_ok=True)
            if item["kind"] == "rename":
                dst.rename(src)
            else:
                shutil.move(str(dst), str(src))
            ok += 1
        except Exception as e:
            failed.append({"op": item, "error": str(e)})
        if on_progress:
            on_progress(idx, len(ops))
    return {"ok": ok, "failed": failed}
