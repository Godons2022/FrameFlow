"""File plans and reversible, no-replace moves on Windows."""

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


@dataclass(frozen=True)
class File:
    path: Path
    identity: tuple
    modified: int

    @classmethod
    def read(cls, path):
        path = Path(path).absolute()
        s = path.stat()
        if path.is_symlink() or not path.is_file() or s.st_nlink > 1:
            raise ValueError(f"仅支持普通文件，已跳过链接或目录：{path.name}")
        return cls(path, (s.st_dev, s.st_ino, s.st_size), s.st_mtime_ns)


@dataclass(frozen=True)
class Change:
    source: File
    target: Path
    modified: int


def plan(
    files,
    prefix="P",
    start=1,
    width=2,
    suffix="",
    direction=-1,
    interval=2,
    rename=True,
):
    now = time.time_ns() // 10**9
    changes = []
    for i, file in enumerate(files):
        target = file.path
        if rename:
            name = f"{prefix}{start + i:0{width}d}{suffix}{target.suffix}"
            if (
                re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                or name.endswith((" ", "."))
                or len(name.encode("utf-16-le")) > 510
                or re.match(
                    r"^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]|conin\$|conout\$) *(\.|$)",
                    name,
                    re.IGNORECASE,
                )
            ):
                raise ValueError("文件名无效，请检查前后缀、保留名称或长度")
            target = target.with_name(name)
        offset = i if direction < 0 else len(files) - 1 - i
        stamp = (now - offset * interval) * 10**9 if direction else file.modified
        changes.append(Change(file, target, stamp))
    return changes


def check(changes):
    sources = {c.source.path for c in changes}
    if len(sources) != len(changes) or len({c.target for c in changes}) != len(changes):
        raise ValueError("有重复的文件或目标名称")
    for c in changes:
        if c.target.parent != c.source.path.parent:
            raise ValueError("目标必须在原文件夹内")
        if File.read(c.source.path) != c.source:
            raise ValueError(f"文件已改变，请重新添加：{c.source.path}")
        if c.target not in sources and os.path.lexists(c.target):
            raise ValueError(f"目标已存在：{c.target}，请调整命名或移走同名文件")


def move(src, dst):
    if os.name != "nt":
        raise OSError("此版本仅支持 Windows")
    os.rename(src, dst)  # Windows never replaces an existing destination


def apply(changes):
    """Return the inverse batch. Reverse successful operations on failure."""
    check(changes)
    positions = [c.source.path for c in changes]
    journal = []

    def relocate(i, target):
        old = positions[i]
        move(old, target)
        positions[i] = target
        journal.append((i, old))

    touched = []
    try:
        for i, c in enumerate(changes):
            if c.source.path.name != c.target.name:
                relocate(i, c.target.with_name(f".fileorder-{uuid4().hex}.tmp"))
        for i, c in enumerate(changes):
            if positions[i] != c.target:
                relocate(i, c.target)
            if c.modified != c.source.modified:
                s = c.target.stat()
                touched.append((i, s.st_atime_ns))
                os.utime(c.target, ns=(s.st_atime_ns, c.modified))
        return [
            Change(File.read(c.target), c.source.path, c.source.modified)
            for c in changes
        ]
    except (OSError, ValueError, OverflowError) as exc:
        errors = []
        for i, atime in reversed(touched):
            try:
                os.utime(positions[i], ns=(atime, changes[i].source.modified))
            except OSError as e:
                errors.append(str(e))
        for i, old in reversed(journal):
            try:
                move(positions[i], old)
                positions[i] = old
            except OSError as e:
                errors.append(str(e))
        if errors:
            details = [
                f"{c.source.path} → {p}"
                for p, c in zip(positions, changes)
                if p != c.source.path
            ]
            raise OSError(
                "回滚未完成，请核对以下文件：\n" + "\n".join(details + errors)
            ) from exc
        raise
