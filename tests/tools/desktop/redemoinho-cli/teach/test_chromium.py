"""A janela do guia de estudo não pode passar pela da lousa."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "teach"
sys.path.insert(0, str(ROOT))

from teach import server  # noqa: E402


def fake_proc(tmp_path, commands):
    for pid, command in commands.items():
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "cmdline").write_bytes(command.encode())
    return tmp_path


def test_profile_match_is_exact(tmp_path):
    proc = fake_proc(
        tmp_path,
        {
            10: "/usr/lib/chromium/chromium\0--user-data-dir=/c/chromium\0--kiosk\0",
            11: "/usr/lib/chromium/chromium\0--user-data-dir=/c/chromium-study\0",
            12: "/usr/lib/chromium/chromium --type=renderer --user-data-dir=/c/chromium --x",
            13: "/usr/lib/chromium/chromium\0--user-data-dir=/c/chromium",
        },
    )
    assert sorted(server.chromium_pids(Path("/c/chromium"), proc)) == [10, 12, 13]
    assert server.chromium_pids(Path("/c/chromium-study"), proc) == [11]


def test_recording_is_stopped_before_obs_closes():
    calls = []

    class Obs:
        active = True

        def record(self, action):
            calls.append(action)
            if action == "stop":
                self.active = False
            return {"outputActive": self.active}

    shared = server.Shared.__new__(server.Shared)
    shared.obs = Obs()
    shared.finish_recording()
    assert calls == ["status", "stop", "status"]
