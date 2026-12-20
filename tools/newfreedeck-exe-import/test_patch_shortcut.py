import pathlib
import subprocess
import tempfile
import unittest

from patch_shortcut import PC_METHOD, patch_dist

SCENARIOS = r"""
const assert = require('node:assert/strict');
let toast = [], sent = [], added = 0, removed = 0, rejected = true, pollData = null;
const downloadPoll = async () => ({ status: 'success', data: pollData });
const window = {
    appStore: { GetAppOverviewByAppID() { throw Error('must not depend on overview'); } },
    SteamClient: { Apps: {
        AddShortcut: async (...args) => {
            added++;
            assert.equal(args[1], '/fixture/A Game.EXE');
            return -2000000000;
        },
        RemoveShortcut: async () => { removed++; },
    }},
};
const toaster = { toast: (v) => toast.push(v) };
const steamFinishImport = async ({ task_id, appid }) => {
    sent.push({ task_id, appid });
    return { status: rejected ? 'error' : 'success' };
};
class Poller {
    constructor() { this._importing = new Map(); }
    /*METHOD*/
}
(async () => {
    const task = { task_id: 'fixture', steam_exe: '/fixture/A Game.EXE', start_dir: '/fixture' };
    const p = new Poller();
    p._importing.set(task.task_id, true);
    await p._nfdFinishPcShortcut(task);
    assert.equal(added, 1);
    assert.equal(removed, 0);
    assert.equal(toast.length, 1);
    assert.equal(p._importing.has(task.task_id), false);
    rejected = false;
    p._importing.set(task.task_id, true);
    await p._nfdFinishPcShortcut(task);
    assert.equal(added, 1);
    assert.equal(removed, 0);
    assert.deepEqual(sent, [{task_id: 'fixture', appid: 2294967296}, {task_id: 'fixture', appid: 2294967296}]);
    assert.equal(p._importing.has(task.task_id), false);
    await p._nfdFinishPcShortcut(task);
    assert.equal(sent.length, 2);
    window.SteamClient.Apps.AddShortcut = async () => ({ unrelated: true });
    await p._nfdFinishPcShortcut({ ...task, task_id: 'invalid' });
    assert.equal(sent.length, 2);
    assert.equal(toast.length, 2);
    assert.equal(removed, 0);
    window.SteamClient.Apps.AddShortcut = async () => 222;
    rejected = true;
    pollData = { import_status: "applying", steam_appid: 222 };
    await p._nfdFinishPcShortcut({ ...task, task_id: 'ack-lost' });
    await p._nfdFinishPcShortcut({ ...task, task_id: 'ack-lost' });
    assert.deepEqual(sent.slice(2), [{task_id: 'ack-lost', appid: 222}]);
    assert.equal(toast.length, 2);
})().catch(e => { console.error(e); process.exitCode = 1; });
"""


class ShortcutPatchTests(unittest.TestCase):
    def test_unknown_bytes_rejected(self):
        with self.assertRaises(ValueError):
            patch_dist(b"untrusted different version")

    def test_handoff_uses_id_once_no_ui_poll_or_remove(self):
        # Run only our independently written function against synthetic mocks.
        with tempfile.TemporaryDirectory() as root:
            source = pathlib.Path(root) / "run.cjs"
            source.write_text(SCENARIOS.replace("/*METHOD*/", PC_METHOD), encoding="utf-8")
            subprocess.run(["node", str(source)], check=True)


if __name__ == "__main__":
    unittest.main()
