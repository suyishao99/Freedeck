from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import ast
import asyncio
import json
import logging
import os
import unittest
from zipfile import ZipFile

from patch_catalog import CATALOG_ENTRY, CATALOG_FILE, catalog_bytes, patch_catalog


class BundledCatalogTest(unittest.IsolatedAsyncioTestCase):
    async def test_installed_plugin_loads_bundle_without_overwriting_existing_cache(self):
        release = Path(os.environ.get("NEWFREEDECK_N03_ZIP", "NewFreedeck.v.0.3.zip"))
        if not release.is_file():
            self.skipTest("set NEWFREEDECK_N03_ZIP to the official release")
        with ZipFile(release) as z:
            tree = ast.parse(patch_catalog(z.read("NewFreedeck/main.py")))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Plugin")
        methods = [n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name in {"_load_catalog_async", "list_catalog"}]
        with TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "defaults").mkdir()
            (base / "defaults" / CATALOG_FILE).write_bytes(catalog_bytes())
            self.assertTrue(CATALOG_ENTRY.endswith(CATALOG_FILE))
            scope = dict(asyncio=asyncio, os=os, __file__=str(base / "main.py"), _state_dir=lambda: str(base),
                         decky=SimpleNamespace(logger=logging.getLogger("catalog-test")), _ok=lambda x: x,
                         _group_catalog_items=lambda items: items)
            exec(compile(ast.Module(body=methods, type_ignores=[]), "catalog-test", "exec"), scope)
            calls = []

            async def refresh(path):
                calls.append(path)

            cache = base / "catalog_cache.json"
            for original in [None, "not JSON", "[]"]:
                if original is not None:
                    cache.write_text(original)
                plug = SimpleNamespace(_refresh_catalog_async=refresh, _enrich_cover=lambda x: x)
                await scope["_load_catalog_async"](plug)
                await asyncio.sleep(0)
                self.assertEqual(len(plug._catalog_items), 4136)
                self.assertEqual(calls, [])
                title = plug._catalog_items[0]["title"]
                search = await scope["list_catalog"](plug, query=title, platform=plug._catalog_items[0]["platform"])
                self.assertEqual(search["items"][0]["title"], title)
                self.assertEqual(cache.exists(), original is not None)
                if original is not None:
                    self.assertEqual(cache.read_text(), original)
            rows = [{"game_id": "test", "title": "Mine", "platform": "pc"}]
            cache.write_text(json.dumps(rows))
            plug = SimpleNamespace(_refresh_catalog_async=refresh)
            await scope["_load_catalog_async"](plug)
            await asyncio.sleep(0)
            self.assertEqual(plug._catalog_items, rows)
            self.assertEqual(calls, [str(cache)])
