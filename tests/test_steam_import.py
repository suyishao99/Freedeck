"""Synthetic files only: no Steam session, game, archive or network required."""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
sys.modules.setdefault("decky", types.ModuleType("decky"))

import steam_shortcuts as shortcut
from tianyi_service import TianyiService


class ExecutableSelectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "game"
        self.root.mkdir()
        self.service = object.__new__(TianyiService)

    def touch(self, path):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
        return str(file)

    def resolve(self, hint=""):
        return self.service._resolve_installed_executable_path(
            task=types.SimpleNamespace(openpath=hint), target_dir=str(self.root)
        )

    def test_nested_exe_wins_over_setup_and_redistributables(self):
        self.touch("Setup.exe")
        self.touch("_CommonRedist/directx/utility.exe")
        path = self.touch("/".join(["outer"] * 10 + ["Game Name.EXE"]))
        self.assertEqual(self.resolve(), path)

    def test_case_insensitive_hint_after_archive_root_was_flattened(self):
        self.touch("other.exe")
        path = self.touch("BIN/游戏 Name.EXE")
        self.assertEqual(self.resolve(r'"Archive\bin\游戏 name.exe"'), path)

    def test_other_file_and_symlink_to_outside_are_not_registered(self):
        self.touch("docs/guide.txt")
        outside = Path(self.temp.name) / "not-game.exe"
        outside.touch()
        (self.root / "Game.exe").symlink_to(outside)
        self.assertEqual(self.resolve("Game.exe"), "")
        self.assertEqual(self.resolve("docs/guide.txt"), "")

    def test_generic_leaf_lookup_still_supports_roms(self):
        path = self.touch("roms/Example.ISO")
        self.assertEqual(self.service._find_path_by_leaf_name(str(self.root) + "/../game", "example.iso"), path)
        self.assertEqual(self.resolve("example.iso"), "")

    def test_keep_existing_non_exe_support(self):
        path = self.touch("launcher/App.AppImage")
        self.assertEqual(self.resolve(), path)


class SteamRegistrationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "steam"
        self.account = self.root / "userdata" / "123" / "config"
        self.account.mkdir(parents=True)
        self.exe = Path(self.temp.name) / "测试 Game.EXE"
        self.exe.touch()

    def register(self):
        with patch.object(shortcut, "_find_steam_root", return_value=str(self.root)):
            return shortcut._upsert_shortcut_sync(
                game_id="synthetic", display_name="测试 Game",
                exe_path=str(self.exe), launch_options="freedeck:tianyi:synthetic"
            )

    def test_without_login_info_skip_placeholder_and_register_idempotently(self):
        (self.root / "userdata" / "0" / "config").mkdir(parents=True)
        (self.root / "userdata" / "999").mkdir()
        cfg = self.account / "shortcuts.vdf"
        original = {"appid": 7, "AppName": "Existing shortcut", "exe": '"/tmp/existing.exe"'}
        cfg.write_bytes(shortcut.vdf.binary_dumps({"shortcuts": {"0": original}}))

        first = self.register()
        second = self.register()
        self.assertTrue(first["ok"], first)
        self.assertTrue(second["ok"], second)
        self.assertEqual(second["action"], "updated")
        self.assertEqual(first["appid"], second["appid"])

        result = shortcut.vdf.binary_loads(cfg.read_bytes())["shortcuts"]
        self.assertEqual(result["0"], original)
        self.assertEqual(len(result), 2)
        self.assertEqual(result["1"]["exe"], f'"{self.exe}"')
        self.assertEqual(result["1"]["StartDir"], f'"{self.exe.parent}"')
        self.assertFalse((self.root / "userdata" / "0" / "config" / "shortcuts.vdf").exists())
        self.assertFalse((self.root / "userdata" / "999" / "config").exists())

    def test_ambiguous_real_accounts_are_not_modified_without_recent_login(self):
        other = self.root / "userdata" / "999" / "config"
        other.mkdir(parents=True)
        self.assertFalse(self.register()["ok"])
        self.assertFalse((self.account / "shortcuts.vdf").exists())
        self.assertFalse((other / "shortcuts.vdf").exists())

        login = self.root / "config" / "loginusers.vdf"
        login.parent.mkdir()
        login.write_text('"users"\n{\n"76561197960265851"\n{\n"MostRecent" "1"\n}\n}\n')
        result = self.register()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["user_id"], "123")
        self.assertTrue((self.account / "shortcuts.vdf").exists())
        self.assertFalse((other / "shortcuts.vdf").exists())

    def test_broken_shortcuts_file_is_not_overwritten(self):
        cfg = self.account / "shortcuts.vdf"
        cfg.write_bytes(b"broken VDF")
        result = self.register()
        self.assertFalse(result["ok"], result)
        self.assertEqual(cfg.read_bytes(), b"broken VDF")


if __name__ == "__main__":
    unittest.main()
