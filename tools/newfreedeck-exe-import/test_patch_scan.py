import ast
import asyncio
import logging
import os
import struct
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from patch_scan import patch_main

N03 = os.environ.get("NEWFREEDECK_N03_ZIP", "/tmp/newfreedeck-work/N03.zip")

class TestN03Scan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(N03) as z:
            cls.original = z.read("NewFreedeck/main.py")
        cls.patched = patch_main(cls.original)
        tree = ast.parse(cls.patched)
        fn, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_nfc_local_pc_exe"]
        plugin, = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Plugin"]
        method, = [n for n in plugin.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "_auto_import_after_extract"]
        minimal_class = ast.ClassDef(name="Plugin", bases=[], keywords=[], body=[method], decorator_list=[])
        cls.lookups = []
        defs = ast.Module(body=[fn, minimal_class], type_ignores=[])
        cls.scope = {
            "os": os,
            "asyncio": asyncio,
            "decky": types.SimpleNamespace(logger=logging.getLogger("nfc-scan-test")),
            "_core": None,
            "_find_steam_userdata_dir": lambda: "/nonexistent/123",
            "_resolve_shortcut_duplicates": lambda *a: cls.lookups.append(a),
        }
        exec(compile(ast.fix_missing_locations(defs), "<patched-scan-only>", "exec"), cls.scope)

    def setUp(self):
        self.root_cm = tempfile.TemporaryDirectory()
        self.addCleanup(self.root_cm.cleanup)
        self.base = Path(self.root_cm.name)
        self.root = self.base / "extracted"
        self.root.mkdir()
        self.lookups.clear()

    def make_pe(self, rel, flags=0x0002, folder=None):
        p = (folder or self.root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        image = bytearray(90)
        image[:2] = b'MZ'
        struct.pack_into("<I", image, 60, 64)
        image[64:68] = b'PE\x00\x00'
        struct.pack_into("<H", image, 86, flags)
        p.write_bytes(image)
        return p

    def run_scan(self, hint=""):
        return self.scope["_nfc_local_pc_exe"](str(self.root), hint)

    def test_deep_uppercase_pe_not_blocked_by_old_low_score(self):
        main = self.make_pe("Deep/Engine/Binaries/Win64/Adventure.EXE")
        for rel in ("Setup.exe", "Tools/unins000.exe", "Redist/prereq.exe", "CrashReportClient.exe"):
            self.make_pe(rel)
        (self.root / "fake.exe").write_text("not a PE")
        self.make_pe("renamed_dll.exe", 0x2002)
        result = self.run_scan()
        self.assertEqual(result["method"], "single_game_exe")
        self.assertEqual(result["exe_path"], str(main))

    def test_windows_hint_case_wrapper_and_spaces_disambiguate(self):
        self.make_pe("other/Game Name.EXE")
        correct = self.make_pe("Bin/Win64/Game Name.EXE")
        result = self.run_scan(r'"C:\Games\Unpacked\BIN\WIN64\game name.exe"')
        self.assertEqual(result["method"], "catalog_suffix")
        self.assertEqual(result["exe_path"], str(correct))

    def test_duplicate_basename_is_not_autoselected(self):
        self.make_pe("1/Win64/Game.exe")
        self.make_pe("2/Win64/Game.exe")
        result = self.run_scan(r'X:\Win64\Game.exe')
        self.assertFalse(result["found"])
        self.assertEqual(result["method"], "ambiguous_game_exe")
        self.assertEqual(result["candidates"], ["1/Win64/Game.exe", "2/Win64/Game.exe"])
        self.assertIn("手动", result["detail"])

    def test_symlink_and_traversal_hints_do_not_register_outside(self):
        outside = self.make_pe("Outside.exe", folder=self.base)
        (self.root / "Outside.exe").symlink_to(outside)
        (self.root / "loop").symlink_to(self.root, target_is_directory=True)
        result = self.run_scan(r'..\Outside.exe')
        self.assertEqual(result["method"], "no_game_exe")
        self.assertFalse(result["found"])

    def test_scan_bound_is_visible(self):
        self.make_pe("/".join(["deep"] * 35) + "/Game.exe")
        result = self.run_scan()
        self.assertEqual(result["method"], "scan_incomplete")

    def invoke_import(self, operational_type="pc", hint=""):
        plugin = self.scope["Plugin"]()
        plugin._catalog_items = [{"game_id": "fixture", "openpath": hint, "title": "Fixture"}]
        plugin._load_settings_dict = lambda: {"lsfg_enabled": False}
        task = {"game_id": "fixture", "extract_output": str(self.root)}
        fake = types.SimpleNamespace(
            classify_game=lambda *_: operational_type,
            is_rom=None, find_emulator_appimage=None, build_rom_launch_args=None,
        )
        with patch.dict(sys.modules, {"install_pipeline": fake}):
            asyncio.run(plugin._auto_import_after_extract("fixture", task))
        return task

    def test_actual_import_method_needs_shortcut_with_no_native_core(self):
        exe = self.make_pe("dir/more/测试 Game.EXE")
        task = self.invoke_import()
        self.assertEqual(task["import_status"], "need_shortcut", task)
        self.assertEqual(task["steam_exe"], str(exe))
        self.assertEqual(task["start_dir"], str(exe.parent))
        self.assertEqual(len(self.lookups), 1)

    def test_actual_ambiguous_import_stops_before_registration(self):
        self.make_pe("Game.exe")
        self.make_pe("GameAlt.exe")
        task = self.invoke_import()
        self.assertEqual(task["import_status"], "failed")
        self.assertIn("多个", task["import_error"])
        self.assertNotIn("steam_exe", task)
        self.assertEqual(self.lookups, [])

    def test_emulator_guard_and_unrecognized_transform_unchanged(self):
        self.assertEqual(self.invoke_import("emulator_tool")["import_error"], "Rust core not loaded")
        with self.assertRaises(ValueError):
            patch_main(self.patched)
        with self.assertRaises(ValueError):
            patch_main(self.original.replace(b"            disc_c = await ", b"            disc_c =  await ", 1))

if __name__ == "__main__":
    unittest.main()
