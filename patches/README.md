# FreeDeck 0.6 EXE import fixes

The source changes on this branch target tag `0.6`. The official [0.6 release archive](https://github.com/panyiwei-home/Freedeck/releases/tag/0.6) contains different Python modules. Do not replace the official package modules with the files from the source tag.

For `freedeck.v.0.6.zip` with SHA-256 `04329d07761c42cc481e97ddd4fc180fa51eb1d0388761424a8c90a18a822c62`, use `freedeck-0.6-release-exe.patch` against a disposable extracted copy. From the extracted `freedeck-plugin` directory, run `git apply --check /path/to/freedeck-0.6-release-exe.patch` first; only if it succeeds run `git apply /path/to/freedeck-0.6-release-exe.patch`. Do not apply to a different version. Keep the official archive and back up the installed plugin before any replacement. No Steam Deck device testing has been performed.

The archive patch changes EXE detection and Steam account selection only. It preserves the packaged shortcut locking and emulator code. The source-branch tests use synthetic files, never launch EXEs, and can run with `python3 -m unittest discover -s tests -v`.
