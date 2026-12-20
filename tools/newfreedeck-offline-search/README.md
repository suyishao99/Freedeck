# NewFreedeck v0.3: local search cache seeder

This independently written helper creates a **new** search cache containing metadata for titles you own or are authorized to list. It does not modify NewFreedeck source, include any original catalog entries, download software, start executables, or edit Steam's files.

Save a UTF-8 `authorized.json` (self-authored metadata only):

```json
[
  {
    "game_id": "local-demo",
    "title": "Sample Demo",
    "title_zh": "本地样例",
    "platform": "pc"
  }
]
```

Required fields: unique `game_id`, `title` and `platform`. Optional: `title_zh`, `title_en`, `genre`. No URL, password, executable path or account fields are accepted.

With the plugin stopped, run this **on your Steam Deck as the player account** (not as root), after confirming the cache directory exists:

```sh
python3 seed_newfreedeck_catalog.py authorized.json \
  --cache-path "$HOME/.local/share/NewFreedeck/catalog_cache.json"
```

If Decky uses a different player home, use the path under that home instead. The helper does not create the directory or overwrite an existing cache, even if the existing entry is a symlink. Then reload the NewFreedeck plugin and search for the title on the Search tab with normal filters.

The v0.3 startup loads this JSON into memory before beginning its background remote refresh; Search reads the in-memory list. A successful remote refresh in the original plugin can still replace the cache. This does not reconnect the original service, provide downloads, or guarantee that platform and curated shelves load immediately (they have separate remote fetches). This path was checked statically against the official N03 release, and the seeder was tested on temporary fixtures, not on a physical Steam Deck.

Run the helper tests with `python3 -m unittest -v`.
