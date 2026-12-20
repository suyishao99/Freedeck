"""Use the bundled metadata catalog when the installed plugin has no usable cache."""
import ast
import gzip
import json
from pathlib import Path

CATALOG_ENTRY = "NewFreedeck/defaults/bundled_offline_catalog.json"
CATALOG_FILE = "bundled_offline_catalog.json"
ANCHOR = "        self._catalog_items = items\n        self._catalog_loaded = True\n"
REFRESH = "        asyncio.create_task(self._refresh_catalog_async(cache_path))\n"
LOAD = '''        bundled = False
        if not isinstance(items, list) or not items or not all(isinstance(item, dict) for item in items):
            items = []
            try:
                def _read_bundled():
                    path = os.path.join(os.path.dirname(__file__), "defaults", "bundled_offline_catalog.json")
                    with open(path, encoding="utf-8") as stream:
                        return _json.load(stream)
                offline = await asyncio.get_running_loop().run_in_executor(None, _read_bundled)
                if isinstance(offline, list) and offline and all(isinstance(row, dict) for row in offline):
                    items = offline
                    bundled = True
                    decky.logger.info("bundled offline catalog: %d games", len(items))
            except (OSError, UnicodeError, ValueError) as error:
                decky.logger.warning("bundled offline catalog unavailable: %s", error)

'''


def catalog_bytes():
    raw = gzip.decompress(Path(__file__).with_name("catalog_cache.json.gz").read_bytes())
    entries = json.loads(raw)
    valid = {"game_id", "title", "title_zh", "title_en", "platform", "genre"}
    if len(entries) != 4136 or not all(
        isinstance(r, dict) and r.keys() <= valid and {"game_id", "title", "platform"} <= r.keys()
        and all(isinstance(v, str) and v and "://" not in v for v in r.values()) for r in entries
    ) or len({r["game_id"] for r in entries}) != len(entries):
        raise ValueError("bundled offline catalog validation failed")
    return raw


def patch_catalog(data: bytes) -> bytes:
    source = data.decode("utf-8")
    tree = ast.parse(source)
    cls = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == "Plugin")
    fn = next(x for x in cls.body if isinstance(x, ast.AsyncFunctionDef) and x.name == "_load_catalog_async")
    lines = source.splitlines(keepends=True)
    old = "".join(lines[fn.lineno - 1:fn.end_lineno])
    if CATALOG_FILE in old or old.count(ANCHOR) != 1 or old.count(REFRESH) != 1:
        raise ValueError("unsupported NewFreedeck catalog startup code")
    new = old.replace(ANCHOR, LOAD + ANCHOR, 1)
    new = new.replace(REFRESH, "        if not bundled:\n    " + REFRESH, 1)
    out = "".join(lines[:fn.lineno - 1]) + new + "".join(lines[fn.end_lineno:])
    ast.parse(out)
    return out.encode()
