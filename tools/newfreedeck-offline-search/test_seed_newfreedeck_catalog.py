import json
from pathlib import Path
import tempfile
import unittest

from seed_newfreedeck_catalog import convert, seed


class SeedTests(unittest.TestCase):
    def test_fixture_round_trip_and_search_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src, dest = root / "authorized.json", root / "catalog_cache.json"
            src.write_text(json.dumps([{"game_id": "local-demo", "title": "Sample Demo", "title_zh": "本地样例", "platform": "PC"}]), encoding="utf-8")
            self.assertEqual(seed(src, dest), 1)
            records = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(records, [{"game_id": "local-demo", "title": "Sample Demo", "title_zh": "本地样例", "platform": "pc"}])
            self.assertNotIn("down_url", records[0])
            # N03 consumes the list shape and reads these fields for offline search.
            self.assertIn("样例", records[0]["title_zh"])

    def test_existing_file_and_dangling_symlink_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src, dest = root / "authorized.json", root / "catalog_cache.json"
            src.write_text('[{"game_id":"demo","title":"Demo","platform":"pc"}]', encoding="utf-8")
            dest.write_text("keep")
            with self.assertRaises(FileExistsError):
                seed(src, dest)
            self.assertEqual(dest.read_text(), "keep")
            dest.unlink()
            dest.symlink_to(root / "not-created")
            with self.assertRaises(FileExistsError):
                seed(src, dest)
            self.assertTrue(dest.is_symlink())
            self.assertFalse((root / "not-created").exists())
            self.assertEqual(len(list(root.iterdir())), 2)

    def test_disallows_urls_in_source_fields_and_duplicate_ids(self):
        game = {"game_id": "x", "title": "Demo", "platform": "pc"}
        with self.assertRaises(ValueError):
            convert([{**game, "down_url": "https://example.invalid/"}])
        with self.assertRaises(ValueError):
            convert([game, game])

    def test_rejects_invalid_top_level_and_nonstrings(self):
        for fixtures in ({}, [], [{"game_id": 1}], [{"game_id": "x", "title": "Demo", "platform": "../pc"}]):
            with self.subTest(fixtures=fixtures), self.assertRaises(ValueError):
                convert(fixtures)


if __name__ == "__main__":
    unittest.main()
