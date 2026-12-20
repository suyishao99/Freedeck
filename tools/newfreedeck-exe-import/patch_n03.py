#!/usr/bin/env python3
"""Write a patched copy of the verified NewFreedeck 0.3 x86 release archive."""
from __future__ import annotations

import argparse
import ast
from copy import copy
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

OFFICIAL_SHA256 = "b33bc4c9170b1758c9ffbbced41650811f769934e0740885a41384d36b35756e"
MAIN = "NewFreedeck/main.py"


def sha256(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        while data := stream.read(1024 * 1024):
            result.update(data)
    return result.hexdigest()


def write_copy(source: Path, destination: Path, transforms, expected_sha: str, additions=None) -> None:
    additions = additions or {}
    if os.path.lexists(destination):
        raise FileExistsError("输出文件已存在；不会覆盖")
    with source.open("rb") as original:
        digest = hashlib.sha256()
        while data := original.read(1024 * 1024):
            digest.update(data)
        if digest.hexdigest() != expected_sha:
            raise ValueError("不是支持的官方 NewFreedeck 0.3 x86 原版安装包")
        original.seek(0)
        with ZipFile(original, "r") as incoming:
            names = incoming.namelist()
            if len(names) != len(set(names)) or not set(transforms).issubset(names) or set(additions).intersection(names):
                raise ValueError("安装包文件结构与预期不符")
            changes = {}
            for name, transform in transforms.items():
                before = incoming.read(name)
                after = transform(before)
                if not isinstance(after, bytes) or before == after:
                    raise ValueError(f"未能应用预期改动：{name}")
                if name.endswith(".py"):
                    ast.parse(after)
                changes[name] = after

            fd, staged_path = tempfile.mkstemp(dir=destination.parent, suffix=".zip", prefix=".n03-patch-")
            try:
                with os.fdopen(fd, "w+b") as staged:
                    with ZipFile(staged, "w") as outgoing:
                        outgoing.comment = incoming.comment
                        for entry in incoming.infolist():
                            cloned = copy(entry)
                            if entry.filename in changes:
                                outgoing.writestr(cloned, changes[entry.filename])
                            else:
                                with incoming.open(entry) as src, outgoing.open(cloned, "w") as dst:
                                    shutil.copyfileobj(src, dst, 1024 * 1024)
                        for name, payload in additions.items():
                            info = ZipInfo(name)
                            info.create_system = 3
                            info.external_attr = 0o100644 << 16
                            outgoing.writestr(info, payload, compress_type=ZIP_DEFLATED)
                    staged.flush()
                    os.fsync(staged.fileno())
                with ZipFile(staged_path) as checked:
                    if checked.namelist() != names + list(additions) or checked.testzip() is not None:
                        raise ValueError("输出压缩包完整性校验失败")
                    for name, payload in {**changes, **additions}.items():
                        if checked.read(name) != payload:
                            raise ValueError(f"重新读取补丁文件失败：{name}")
                # Atomically publish a complete file; cannot overwrite any existing path.
                os.link(staged_path, destination)
            finally:
                os.unlink(staged_path)


def main() -> None:
    from patch_catalog import CATALOG_ENTRY, catalog_bytes, patch_catalog
    from patch_scan import patch_main
    from patch_shortcut import REL_PATH, patch_dist

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="GitHub 官方 NewFreedeck.v.0.3.zip")
    parser.add_argument("output", type=Path, help="新文件名；不会覆盖已有文件")
    args = parser.parse_args()
    name = str(REL_PATH)
    if not name.startswith("NewFreedeck/"):
        name = "NewFreedeck/" + name
    try:
        write_copy(args.original, args.output, {MAIN: lambda data: patch_catalog(patch_main(data)), name: patch_dist}, OFFICIAL_SHA256, {CATALOG_ENTRY: catalog_bytes()})
    except (OSError, RuntimeError, ValueError, SyntaxError, BadZipFile) as error:
        parser.exit(2, f"未生成补丁包：{error}\n")
    print(f"已生成：{args.output}\nSHA-256: {sha256(args.output)}")


if __name__ == "__main__":
    main()
