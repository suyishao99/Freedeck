#!/usr/bin/env python3
"""Seed a new NewFreedeck v0.3 search cache from authorized metadata only."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

MAX_BYTES = 8 * 1024 * 1024
FIELDS = frozenset({"game_id", "title", "title_zh", "title_en", "platform", "genre"})


def convert(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("expected a non-empty JSON array")
    result = []
    ids = set()
    for number, row in enumerate(raw, 1):
        if not isinstance(row, dict) or row.keys() - FIELDS:
            raise ValueError(f"row {number}: only metadata fields are accepted")
        if not all(isinstance(value, str) and len(value) <= 512 for value in row.values()):
            raise ValueError(f"row {number}: fields must be strings of at most 512 characters")
        data = {key: value.strip() for key, value in row.items()}
        game_id = data.get("game_id", "")
        platform = data.get("platform", "").lower()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", game_id) or game_id in ids:
            raise ValueError(f"row {number}: game_id must be a unique short identifier")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", platform) or platform == "all":
            raise ValueError(f"row {number}: platform must be an identifier such as pc")
        if not data.get("title"):
            raise ValueError(f"row {number}: title is required")
        ids.add(game_id)
        result.append({**data, "platform": platform})
    return result


def seed(src, dest):
    if dest.name != "catalog_cache.json":
        raise ValueError("destination filename must be catalog_cache.json")
    with src.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds 8 MiB")
    rows = convert(json.loads(raw.decode("utf-8-sig")))
    # Stage in the same directory; hard-linking publishes the complete file atomically
    # and fails (including on a dangling symlink) if a cache already exists.
    fd, tmp = tempfile.mkstemp(prefix=".newfreedeck-catalog-", dir=dest.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(rows, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, dest)
    finally:
        os.unlink(tmp)
    return len(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path, help="JSON array containing only metadata you are authorized to use")
    cli.add_argument("--cache-path", type=Path, required=True, help="explicit path to a new catalog_cache.json")
    args = cli.parse_args()
    try:
        count = seed(args.input, args.cache_path)
    except FileExistsError:
        cli.exit(2, "Existing cache left unchanged; this tool never overwrites it.\n")
    except (OSError, UnicodeError, ValueError) as error:
        cli.exit(2, f"No cache installed: {error}\n")
    print(f"Seeded {count} metadata entries. Reload the NewFreedeck plugin before searching.")


if __name__ == "__main__":
    main()
