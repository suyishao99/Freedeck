"""Independent source transformation for the NewFreedeck N03 PC EXE scan."""
import ast
import hashlib


MARKER = "def _nfc_local_pc_exe("
GUARD = '''        if not _core:
            task["import_status"] = "failed"
            task["import_error"] = "Rust core not loaded"
            return

'''
DISCOVER_BLOCK_SHA256 = "46bd0dc60979a885a83cab430c7c7e3458674d242b7a8bc297d18f99220d1c28"
ERROR_LINE = '''                    task["import_error"] = f"exe not found (method={disc.get('method','?')})"'''
TOOL_LINE = '''            is_emulator_tool = str(game_id).endswith("_emulator")'''
SCAN_SOURCE = r'''
def _nfc_local_pc_exe(extract_output, openpath):
    """Select a contained Windows game executable without loading native code."""
    import ntpath
    import os
    import re
    import stat

    excluded_dirs = {
        "_commonredist", "redist", "redistributables", "vcredist", "directx",
        "prerequisites", "easyanticheat", "easyanticheat_eos", "__macosx",
    }
    excluded_exe = re.compile(
        r"^(?:(?:unins(?:tall)?\d*|uninst(?:all)?|setup|install(?:er)?)(?:$|[_. -])"
        r"|(?:vc[_-]?redist|unitycrashhandler|crashreportclient|crashpad_handler|"
        r"dxsetup|dotnetfx|dotnet[-_]|ue4prereqsetup|ueprereqsetup|"
        r"easyanticheat(?:_eos)?_setup|battleye_install))"
    )

    def result(method, candidates=(), exe_path="", detail=""):
        return {
            "found": bool(exe_path),
            "exe_path": exe_path,
            "candidates": list(candidates),
            "method": method,
            "detail": detail,
        }

    if not extract_output:
        return result("invalid_root", detail="未指定解压目录")
    root = os.path.realpath(extract_output)
    if not os.path.basename(root) or not os.path.isdir(root):
        return result("invalid_root", detail="解压目录无效")

    hint = str(openpath or "").strip()
    if len(hint) >= 2 and hint[0] == hint[-1] and hint[0] in ("'", '"'):
        hint = hint[1:-1]
    _, hint = ntpath.splitdrive(hint.replace("/", "\\"))
    hint_parts = tuple(part.casefold() for part in hint.split("\\") if part not in ("", "."))
    if ".." in hint_parts or not hint_parts or not hint_parts[-1].endswith(".exe"):
        hint_parts = ()

    def is_windows_image(path):
        resolved = os.path.realpath(path)
        if os.path.commonpath((root, resolved)) != root or resolved != path:
            return False
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    return False
                dos = stream.read(64)
                if len(dos) < 64 or dos[:2] != b"MZ":
                    return False
                offset = int.from_bytes(dos[60:64], "little")
                if offset < 64 or offset > info.st_size - 24:
                    return False
                stream.seek(offset)
                coff = stream.read(24)
                flags = int.from_bytes(coff[22:24], "little")
                return coff[:4] == b"PE\x00\x00" and bool(flags & 0x0002) and not bool(flags & 0x2000)
        except (OSError, ValueError):
            return False

    candidates = []
    incomplete = False
    visited = 0

    def on_error(_exc):
        nonlocal incomplete
        incomplete = True

    for dirpath, dirs, names in os.walk(root, topdown=True, onerror=on_error, followlinks=False):
        rel = os.path.relpath(dirpath, root)
        depth = 0 if rel == "." else len(rel.split(os.path.sep))
        visited += 1 + len(dirs) + len(names)
        if visited > 60000:
            incomplete = True
            break
        dirs[:] = [
            name for name in dirs if name.casefold() not in excluded_dirs
            and not os.path.islink(os.path.join(dirpath, name))
        ]
        if depth >= 32 and dirs:
            incomplete = True
            dirs[:] = []
        for name in names:
            stem, ext = os.path.splitext(name.casefold())
            if ext != ".exe" or excluded_exe.match(stem):
                continue
            path = os.path.join(dirpath, name)
            if is_windows_image(path):
                relative = os.path.relpath(path, root)
                parts = tuple(part.casefold() for part in relative.split(os.path.sep))
                candidates.append((relative, parts, path))
                if len(candidates) >= 200:
                    incomplete = True
                    break
        if len(candidates) >= 200:
            break

    # Exact relative match is accepted even if an unrelated subtree could not be read.
    exact = [row for row in candidates if hint_parts and row[1] == hint_parts]
    if len(exact) == 1:
        return result("catalog_exact", [exact[0][0]], exact[0][2])
    if incomplete:
        return result("scan_incomplete", detail="EXE 扫描未完整完成，请用 Steam 手动添加正确的 .exe")
    if not candidates:
        return result("no_game_exe", detail="解压目录未找到游戏 EXE；安装器、卸载器和依赖程序不会被导入")

    if hint_parts:
        def common_suffix(parts):
            matches = 0
            for expected, actual in zip(reversed(hint_parts), reversed(parts)):
                if expected != actual:
                    break
                matches += 1
            return matches

        ranked = [(common_suffix(parts), rel, path) for rel, parts, path in candidates]
        best = max(score for score, _, _ in ranked)
        leaders = [(rel, path) for score, rel, path in ranked if score == best]
        if best and len(leaders) == 1:
            rel, path = leaders[0]
            return result("catalog_suffix", [rel], path)
        if best:
            candidates = [(rel, (), path) for rel, path in leaders]

    if len(candidates) == 1:
        rel, _, path = candidates[0]
        return result("single_game_exe", [rel], path)

    names = sorted((rel for rel, _, _ in candidates), key=lambda name: (name.casefold(), name))
    preview = "、".join(name[:96] for name in names[:4])
    if len(names) > 4:
        preview += f"（共 {len(names)} 个）"
    return result(
        "ambiguous_game_exe",
        names[:12],
        detail=f"发现多个可能的游戏 EXE：{preview}。未自动导入，请用 Steam 手动添加正确的 .exe",
    )
'''

def patch_main(data: bytes) -> bytes:
    """Transform only the known N03 scan and error handoff; do not load the plugin."""
    text = data.decode("utf-8")
    if MARKER in text:
        raise ValueError("NewFreedeck EXE patch already present")
    tree = ast.parse(text)
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Plugin"]
    if len(classes) != 1:
        raise ValueError("Unsupported NewFreedeck Plugin location")
    cls = classes[0]
    methods = [node for node in cls.body if isinstance(node, ast.AsyncFunctionDef)
               and node.name == "_auto_import_after_extract"]
    if len(methods) != 1:
        raise ValueError("Unsupported NewFreedeck import method")
    method = methods[0]
    lines = text.splitlines(keepends=True)
    before = "".join(lines[:method.lineno-1])
    body = "".join(lines[method.lineno-1:method.end_lineno])
    after = "".join(lines[method.end_lineno:])
    if any(body.count(anchor) != 1 for anchor in (GUARD, TOOL_LINE, ERROR_LINE)):
        raise ValueError("Unsupported NewFreedeck PC scan anchors")

    begin = body.index("            disc_c = await ")
    end = body.index("\n\n" + TOOL_LINE, begin)
    block = body[begin:end]
    if hashlib.sha256(block.encode()).hexdigest() != DISCOVER_BLOCK_SHA256:
        raise ValueError("Unsupported NewFreedeck Rust discovery block")
    new_block = '''            if game_type == "pc":
                disc = await loop.run_in_executor(None, _nfc_local_pc_exe, extract_output, openpath)
            else:
''' + "".join("    " + line for line in block.splitlines(keepends=True))
    body = body.replace(block, new_block, 1)
    body = body.replace(GUARD, GUARD.replace("if not _core:", 'if game_type != "pc" and not _core:'), 1)
    body = body.replace(ERROR_LINE, '''                    task["import_error"] = disc.get("detail") or "未找到游戏 EXE"''', 1)
    insert = len("".join(lines[:cls.lineno-1]))
    patched = before[:insert] + "\n" + SCAN_SOURCE + "\n\n" + before[insert:] + body + after
    ast.parse(patched)
    return patched.encode("utf-8")
