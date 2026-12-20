# NewFreedeck 0.3 (N03) EXE 导入修复

仅匹配 [NewFreedeck v0.3 官方 x86 发布包](https://github.com/panyiwei-home/Freedeck/releases/tag/N03) 中的 `NewFreedeck.v.0.3.zip`，不是 GitHub 的自动 Source code 压缩包，不适用于 ARM64、FreeDeck 0.6 或其他版本。

## 生成本地测试包

保留本目录内的 Python 脚本和 catalog_cache.json.gz，用 Python 3.10+ 运行：

```sh
python3 patch_n03.py NewFreedeck.v.0.3.zip NewFreedeck.zip
```

工具校验官方 SHA-256，只生成新的本地 ZIP，不联网，不覆盖原包或输出文件，也不修改已安装插件、Steam 或游戏文件。GitHub 分支不分发改过的上游安装包。

保留原包，备份现用 NewFreedeck 插件及其设置，再用 Decky 的本地 ZIP 安装入口测试新包。不要混装 FreeDeck 0.6 的补丁。如需回退，用备份或原版包还原。

## 建议验证

- 用自己拥有或获授权的样例，测试一款主程序藏在多层目录、且旁边有安装器的游戏。
- 用包含多个候选的样例确认不选安装器、不会乱猜。
- 导入后等 Steam 游戏库刷新，再验证入口可见、没有重复、能通过正确的兼容层启动。
- 本补丁不恢复原目录服务器，也不替换现有下载流程。没有运行实际游戏或在物理 Steam Deck 上测试。

## 内置离线目录

新生成的安装包自带由旧版 FreeDeck 目录转换的 4,136 条搜索记录（其中 2,497 条 PC）。当设备没有可用缓存时，NewFreedeck 启动自动读取内置目录，原缓存不被覆盖，也不用手动复制 JSON。内置目录仅有游戏名、平台和分类等元数据，不包括下载地址、提取码或启动路径。正常缓存仍优先；平台推荐页可能继续使用原有网络接口。
