"""recordings/ e renders/ por lesson: ~/Videos/Autonomia Tecnológica/<lesson>/."""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "teach"
sys.path.insert(0, str(ROOT))

from teach import config  # noqa: E402
from teach import obs_client  # noqa: E402
from teach import server  # noqa: E402


@pytest.fixture
def scripts(tmp_path, monkeypatch):
    base = tmp_path / "scripts"
    for index, name in enumerate(("randomness", "outra")):
        folder = base / name
        folder.mkdir(parents=True)
        pauta = folder / "script.md"
        pauta.write_text("# 1. B\n", encoding="utf-8")
        mtime = 1_000_000 + index  # "outra" is the newest
        import os

        os.utime(pauta, (mtime, mtime))
    monkeypatch.setattr(config, "scripts_dir", lambda cfg=None: base)
    monkeypatch.setattr(config, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(config, "LESSON_FILE", tmp_path / "cache" / "lesson")
    return base


def test_lesson_is_never_guessed(scripts):
    config.set_active_lesson("outra")  # even a remembered one does not count
    with pytest.raises(ValueError, match="diga qual é a aula"):
        config.resolve_lesson(None)


def test_unknown_lesson_is_refused_with_the_list(scripts):
    with pytest.raises(ValueError) as error:
        config.resolve_lesson("aleatoriedde")  # typo: no stray folder is ever made
    assert "randomness" in str(error.value) and "outra" in str(error.value)


def test_chosen_lesson_wins_over_the_newest_until_forgotten(scripts):
    config.set_active_lesson("randomness")
    assert config.latest_script() == scripts / "randomness" / "script.md"
    config.set_active_lesson(None)
    assert config.latest_script() == scripts / "outra" / "script.md"


def test_record_dir_is_output_dir_plus_lesson(scripts):
    cfg = {"output_dir": "~/Videos/Autonomia Tecnológica"}
    assert config.record_dir("randomness", cfg) == (
        Path.home() / "Videos" / "Autonomia Tecnológica" / "randomness" / "recordings"
    )
    assert config.render_dir("randomness", cfg) == (
        Path.home() / "Videos" / "Autonomia Tecnológica" / "randomness" / "renders"
    )


def test_render_name_starts_with_the_time_so_the_last_is_the_newest():
    import datetime

    from teach import command as cli

    name = cli.render_name("editado", "mp4", datetime.datetime(2026, 12, 11, 12, 5, 10))
    assert name == "2026-12-11 12-05-10 editado.mp4"


class FakeObs:
    def __init__(self, active=False):
        self.active = active
        self.calls = []

    def record(self, action):
        self.calls.append(("record", action))
        return {"outputActive": self.active}

    def set_record_dir(self, path):
        self.calls.append(("dir", path))


def make_shared(tmp_path):
    cfg = {"output_dir": str(tmp_path / "videos"), "media_pool": str(tmp_path / "pool")}
    with mock.patch.object(server.Shared, "_load_media_state"):
        shared = server.Shared(cfg)
    shared.lesson = "randomness"
    shared.obs = FakeObs()
    return shared


def test_a_new_take_is_pointed_at_the_lesson_folder_first(scripts, tmp_path):
    shared = make_shared(tmp_path)
    with mock.patch.object(shared, "ensure_obs", return_value=shared.obs):
        shared.record("toggle")
    kinds = [call[0] for call in shared.obs.calls]
    assert kinds == ["record", "dir", "record"]  # status, folder, then the toggle
    folder = Path(shared.obs.calls[1][1])
    assert folder == tmp_path / "videos" / "randomness" / "recordings" and folder.is_dir()


def test_stopping_a_take_does_not_touch_the_folder(scripts, tmp_path):
    shared = make_shared(tmp_path)
    shared.obs.active = True
    with mock.patch.object(shared, "ensure_obs", return_value=shared.obs):
        shared.record("toggle")
    assert [c[0] for c in shared.obs.calls] == ["record", "record"]


def test_old_obs_websocket_falls_back_to_the_profile_parameter():
    obs = obs_client.Obs.__new__(obs_client.Obs)
    seen = []

    def request(kind, data=None):
        seen.append((kind, data))
        if kind == "SetRecordDirectory":
            raise obs_client.ObsError("unknown request")
        return {}

    obs.request = request
    obs.set_record_dir("/x/y")
    assert seen[-1][0] == "SetProfileParameter"
    assert seen[-1][1]["parameterValue"] == "/x/y"


def test_collection_mic_is_the_default_with_rnnoise():
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_scenes", ROOT / "obs" / "make_scenes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    mic = module.build_collection()["AuxAudioDevice1"]
    assert mic["settings"]["device_id"] == "default"  # a pinned name recorded silence
    assert [(f["id"], f["settings"]["method"]) for f in mic["filters"]] == [
        ("noise_suppress_filter_v2", "rnnoise")
    ]


def test_desktop_audio_starts_muted_and_out_of_every_track():
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_scenes", ROOT / "obs" / "make_scenes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    desktop = module.build_collection()["DesktopAudioDevice1"]
    assert desktop["muted"] is True
    assert desktop["mixers"] == 0  # fora de todas as trilhas: não entra na gravação


def test_lesson_new_takes_only_a_title(tmp_path, monkeypatch):
    import json

    from teach import script

    base = tmp_path / "scripts"
    monkeypatch.setattr(config, "scripts_dir", lambda cfg=None: base)
    folder, path = script.create_lesson("Introdução ao Autonomia", "quem sou e o que é o canal")
    assert folder.name == "introducao-ao-autonomia"  # derived, no accents
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["title"] == "Introdução ao Autonomia" and data["description"]
    assert not (folder / "pauta.md").exists() and not (folder / "script.md").exists()
    assert config.lessons() == [folder.name]  # a lesson without roteiro is still a lesson
    # start accepts the title, in any case and with or without accents
    for typed in ("Introdução ao Autonomia", "introducao ao autonomia", "introducao-ao-autonomia"):
        assert config.resolve_lesson(typed) == folder.name
    with pytest.raises(ValueError):
        config.resolve_lesson("introducao ao autonomi")
    with pytest.raises(RuntimeError):
        script.create_lesson("Introdução ao Autonomia")

    class Args:
        path = folder.name

    script.cmd_new(Args)
    assert (folder / "script.md").is_file()
    assert json.loads(path.read_text(encoding="utf-8"))["script"] == "script.md"


def test_lessons_listing_puts_the_last_opened_first(scripts, capsys):
    from teach import command as cli

    config.set_active_lesson("randomness")
    cli.cmd_list(None, None)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split("\t")[0] == "randomness"
    assert {line.split("\t")[0] for line in lines} == {"outra", "randomness"}


def _cli_package():
    """The `redemoinho_cli` package of this checkout (the folder above the extension)."""
    if str(ROOT.parent) not in sys.path:
        sys.path.append(str(ROOT.parent))
    from redemoinho_cli.app import main as cli_main
    from redemoinho_cli.ext import manifest

    return manifest, cli_main


def test_extension_manifest_is_valid_for_the_redemoinho_cli():
    """The CLI loads the extension from its manifest: python entry, lessons as completion source."""
    import argparse

    manifest, _ = _cli_package()
    spec = manifest.load(ROOT).commands["teach"]
    assert spec.entry == "teach.command:main"
    assert spec.complete == {"start": "list"}
    from teach import command as cli

    # the manifest (help and completion) and the parser declare the same subcommands
    parser = cli.build_parser()
    action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    assert set(action.choices) - {"serve"} == set(spec.subcommands)


def test_scene_texts_exist_for_every_scene():
    texts = json.loads((ROOT / "i18n" / "pt-BR.json").read_text(encoding="utf-8"))
    for scene in "123456":
        assert texts.get("key." + scene)


def test_help_comes_from_the_manifest_and_is_plain_when_piped():
    """`redemoinho teach` and `--help` are drawn by the CLI; teach keeps no help text of its own."""
    manifest, cli_main = _cli_package()
    spec = manifest.load(ROOT).commands["teach"]
    out = cli_main.extension_help_text(
        "teach", spec.description, spec.subcommands, notes=spec.notes
    )
    assert "\x1b[" not in out and "start" in out and "Ctrl+Enter" in out
    from teach import command as cli

    assert not hasattr(cli, "help_text")


def test_article_opens_only_for_a_lesson_that_has_one(tmp_path, monkeypatch):
    base = tmp_path / "scripts"
    (base / "with").mkdir(parents=True)
    (base / "with" / "lesson.json").write_text('{"title": "Com artigo"}', encoding="utf-8")
    (base / "with" / "texto.md").write_text("# Artigo\n\ntexto\n", encoding="utf-8")
    (base / "without").mkdir()
    (base / "without" / "lesson.json").write_text('{"title": "Sem artigo"}', encoding="utf-8")
    monkeypatch.setattr(config, "scripts_dir", lambda cfg=None: base)
    monkeypatch.setattr(config, "CACHE", tmp_path / "cache")
    shared = make_shared(tmp_path)
    shared.cfg = {**shared.cfg, "board": {"chromium": "chromium"}, "window": {"article": True}}
    with mock.patch.object(server.shutil, "which", return_value="/usr/bin/chromium"), mock.patch.object(
        server.subprocess, "Popen"
    ) as popen, mock.patch.object(server, "chromium_running", return_value=False):
        shared.lesson = "without"
        assert shared.start_article() is False and not popen.called
        shared.lesson = "with"
        assert shared.start_article() is True
    command = popen.call_args[0][0]
    assert command[1].startswith("--app=file://") and any("chromium-article" in part for part in command)
    html = (tmp_path / "cache" / "article.html").read_text(encoding="utf-8")
    assert "artigo</title>" in html  # the sway rule matches this title


def _obs_recording_requests():
    from teach import obs_client

    obs = obs_client.Obs.__new__(obs_client.Obs)
    obs._item_ids = {}
    calls = []

    def request(kind, data=None):
        calls.append((kind, data))
        if kind == "GetSceneItemId":
            return {"sceneItemId": {"Câmera": 2, "Ink": 3}.get(data["sourceName"], 1)}
        return {}

    obs.request = request
    return obs, calls


def test_ink_layer_is_off_only_while_the_camera_is_full():
    """Ink lays every non-black pixel of the board over the camera: the "CÂMERA" label (and the
    cursor, if captured) would be recorded. So the layer is off for a full camera and on elsewhere."""
    for layout, ink_on in (("full", False), ("corner", True), ("off", True)):
        obs, calls = _obs_recording_requests()
        obs.set_camera_layout(layout)
        ink = [d for kind, d in calls if kind == "SetSceneItemEnabled" and d["sceneItemId"] == 3]
        assert ink and ink[0]["sceneItemEnabled"] is ink_on, layout


def test_collection_hides_the_capture_cursor_and_lowers_the_mic():
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_scenes", ROOT / "obs" / "make_scenes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    collection = module.build_collection()
    screen = next(s for s in collection["sources"] if s["id"] == "pipewire-screen-capture-source")
    assert screen["settings"]["ShowCursor"] is False
    assert collection["AuxAudioDevice1"]["volume"] == 0.7


def test_board_labels_the_camera_scene():
    board = (ROOT / "board" / "board.js").read_text(encoding="utf-8")
    page = (ROOT / "board" / "index.html").read_text(encoding="utf-8")
    assert 'id="scene-label"' in page and "CÂMERA" in page
    assert 'state.program.kind !== "camera"' in board


def test_parser_declares_arguments_only_and_every_one_is_in_the_manifest():
    """Help texts live in the manifest; argparse carries none, and no argument is left undescribed."""
    import argparse

    manifest, _ = _cli_package()
    spec = manifest.load(ROOT).commands["teach"]
    from teach import command as cli

    action = next(a for a in cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    for name in spec.subcommands:
        parser = action.choices[name]
        declared = [a for a in parser._actions if not isinstance(a, argparse._HelpAction)]
        assert all(a.help is None for a in declared), name
        assert bool(declared) == bool(spec.args.get(name)), name


def test_subcommand_help_is_drawn_by_the_cli_and_sway_calls_still_run():
    manifest, cli_main = _cli_package()
    from redemoinho_cli.ext import loader

    catalog = loader.load_catalog({}, (ROOT,), ROOT)
    command = catalog.commands["teach"]
    assert cli_main.help_request(command, ["start", "--help"]) == "start"
    assert cli_main.help_request(command, ["--help"]) == ""
    for shortcut in (["scene", "5"], ["scene", "6"], ["record", "toggle"], ["record", "toggle_pause"]):
        assert cli_main.help_request(command, shortcut) is None
    text = cli_main.subcommand_help_text("teach", "start", command.subcommands["start"], command.args["start"])
    assert "redemoinho teach start <lesson>" in text and "Argumentos:" in text


@pytest.mark.parametrize("argv, expected", [
    (["scene", "6"], ("/api/scene", {"n": "6"})),
    (["record", "toggle"], ("/api/record", {"action": "toggle"})),
])
def test_sway_shortcut_commands_reach_the_server(argv, expected, monkeypatch, tmp_path):
    _cli_package()
    from redemoinho_cli.ext.testing import FakeContext
    from teach import command as cli

    calls = []
    monkeypatch.setattr(cli, "api", lambda path, payload=None: calls.append((path, payload)) or {})
    assert cli.main(FakeContext(tmp_path), argv) == 0
    assert calls == [expected]


def test_dead_screen_portal_is_restarted_before_obs(tmp_path):
    shared = make_shared(tmp_path)
    calls = []

    def run(command, **_):
        calls.append(command[2])
        return mock.Mock(returncode=3 if command[2] == "is-active" else 0)

    with mock.patch.object(server.shutil, "which", return_value="/usr/bin/systemctl"), mock.patch.object(
        server.subprocess, "run", side_effect=run
    ), mock.patch.object(server.time, "sleep"):
        shared.ensure_screen_portal()
    assert calls == ["is-active", "restart"]
