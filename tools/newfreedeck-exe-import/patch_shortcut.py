"""Locally patch the exact NewFreedeck N03 shipped frontend; no embedded original file."""
import hashlib

REL_PATH = "NewFreedeck/dist/index-CFHveotf.js"
BASE_SHA256 = "908f07fd8dfa399499a85e9dc6cdb930300aa5a77b119241414338a165eaaef2"

METHOD_ANCHOR = "    async _createShortcutAndFinish(task) {\n"
PC_METHOD = """    async _nfdFinishPcShortcut(task) {
        const taskId = task.task_id;
        const apps = window.SteamClient?.Apps;
        // Keep the returned ID across polls. The Steam overview may not exist yet.
        this._nfdPcShortcuts ??= new Map();
        let record = this._nfdPcShortcuts.get(taskId);
        if (!record) {
            record = { appId: 0, accepted: false };
            this._nfdPcShortcuts.set(taskId, record);
            try {
                if (typeof apps?.AddShortcut !== "function")
                    throw new Error("Steam 快捷方式接口不可用");
                const result = await apps.AddShortcut(
                    String(task.game_title || ""), String(task.steam_exe || ""),
                    String(task.start_dir || ""), String(task.launch_options || "")
                );
                const appId = typeof result === "number" || typeof result === "string" && /^-?\\d+$/.test(result)
                    ? Number(result) : NaN;
                if (!Number.isInteger(appId) || appId < -2147483648 || appId > 4294967295 || appId === 0)
                    throw new Error("Steam 没有返回有效的快捷方式 AppID，请先检查 Steam 库再重试");
                record.appId = appId >>> 0;
            }
            catch (e) {
                toaster.toast({ title: "Steam 导入未确认", body: String(e?.message || e), duration: 5000 });
                return;
            }
        }
        if (!record.appId)
            return;
        try {
            if (!record.accepted) {
                const result = await steamFinishImport({ task_id: taskId, appid: record.appId });
                if (result?.status !== "success")
                    throw new Error(result?.message || "后端没有确认快捷方式");
                record.accepted = true;
            }
        }
        catch (e) {
            // An RPC can fail after the backend already accepted the same AppID.
            // Verify terminal/applying state before we consider sending that ID again.
            try {
                const poll = await downloadPoll({ task_id: taskId });
                const data = poll?.status === "success" ? poll.data : null;
                if (["applying", "complete"].includes(data?.import_status)
                    && (Number(data?.steam_appid) >>> 0) === record.appId)
                    record.accepted = true;
            }
            catch { }
            if (!record.accepted)
                toaster.toast({ title: "快捷方式已创建，配置尚未确认", body: String(e?.message || e), duration: 5000 });
        }
        finally {
            if (record.accepted || !record.retryUsed) {
                if (!record.accepted)
                    record.retryUsed = true;
                this._importing.delete(taskId);
            }
        }
    }
"""
PC_ROUTE = """        if (/\\.exe$/i.test(String(task.steam_exe || ""))) {
            await this._nfdFinishPcShortcut(task);
            return;
        }
"""
CLEANUP_ANCHOR = "            this._doneNotified.delete(taskId);\n            this._importing.delete(taskId);"
CLEANUP = "\n            this._nfdPcShortcuts?.delete(taskId);"


def patch_dist(data: bytes) -> bytes:
    actual = hashlib.sha256(data).hexdigest()
    if actual != BASE_SHA256:
        raise ValueError(f"Unsupported or already patched NewFreedeck dist file: SHA-256 {actual}")
    source = data.decode("utf-8")
    if source.count(METHOD_ANCHOR) != 1 or source.count(CLEANUP_ANCHOR) != 1:
        raise ValueError("NewFreedeck PC shortcut anchors are not unique")
    source = source.replace(METHOD_ANCHOR, PC_METHOD + METHOD_ANCHOR + PC_ROUTE)
    source = source.replace(CLEANUP_ANCHOR, CLEANUP_ANCHOR + CLEANUP)
    return source.encode("utf-8")
