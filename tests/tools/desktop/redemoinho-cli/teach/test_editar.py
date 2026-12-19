"""`redemoinho teach editar`: whisper e projeto do Kdenlive no mesmo pedido."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5] / "tools" / "desktop" / "redemoinho-cli" / "teach"
sys.path.insert(0, str(ROOT))

from teach import command, config  # noqa: E402


class _Out:
    def __init__(self):
        self.lines = []

    def say(self, text):
        self.lines.append(("say", text))

    def ok(self, text):
        self.lines.append(("ok", text))

    def warn(self, text):
        self.lines.append(("warn", text))

    def error(self, text):
        self.lines.append(("error", text))


class _Ctx:
    def __init__(self):
        self.out = _Out()
        self.t = lambda key, **params: key


def _setup(tmp_path, monkeypatch):
    lesson = tmp_path / "scripts" / "aula"
    lesson.mkdir(parents=True)
    (lesson / "lesson.json").write_text(json.dumps({"title": "Aula"}))
    take = tmp_path / "aula" / "recordings" / "2026-12-17 13-53-49.mp4"
    take.parent.mkdir(parents=True)
    take.write_bytes(b"0" * 10)
    monkeypatch.setattr(config, "scripts_dir", lambda cfg=None: tmp_path / "scripts")
    monkeypatch.setattr(config, "output_dir", lambda cfg=None: tmp_path)
    monkeypatch.setattr(config, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(config, "LESSON_FILE", tmp_path / "cache" / "lesson")
    monkeypatch.setattr(config, "whisper_python", lambda cfg=None: "python-whisper")
    monkeypatch.setattr(config, "whisper_model", lambda cfg=None: tmp_path / "models" / "fw")
    monkeypatch.setattr(command, "ROOT", ROOT)
    return tmp_path / "cache" / "subtitles" / "aula.words.json"


def test_editar_transcreve_primeiro_e_corta_com_as_palavras(tmp_path, monkeypatch):
    words = _setup(tmp_path, monkeypatch)
    ran = []
    monkeypatch.setattr(command.subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or type("R", (), {"returncode": 0})())
    ctx = _Ctx()
    args = command.build_parser().parse_args(["editar", "Aula"])
    assert command.cmd_editar(ctx, args) == 0
    assert len(ran) == 2
    whisper, project = ran
    assert project[project.index("--project") - 1].endswith("aula-previa.kdenlive")
    assert "--words" in project and project[project.index("--words") + 1] == str(words)
    assert "transcribe" in whisper and "subtitles.py" in " ".join(whisper)
    assert whisper[-2:] == ["--model", str(tmp_path / "models" / "fw")]
    assert "python-whisper" in whisper
    assert any("polish.done" in text for _, text in ctx.out.lines)


def test_editar_nao_corta_se_o_whisper_falhar(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ran = []
    monkeypatch.setattr(command.subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or type("R", (), {"returncode": 3})())
    args = command.build_parser().parse_args(["editar", "Aula"])
    assert command.cmd_editar(_Ctx(), args) == 3
    assert len(ran) == 1


def test_editar_project_only_espera_o_whisper_antes_do_corte(tmp_path, monkeypatch):
    words = _setup(tmp_path, monkeypatch)
    ran = []
    monkeypatch.setattr(command.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Popen")))
    monkeypatch.setattr(command.subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or type("R", (), {"returncode": 0})())
    args = command.build_parser().parse_args(["editar", "Aula", "--project-only"])
    assert command.cmd_editar(_Ctx(), args) == 0
    assert len(ran) == 2
    assert "transcribe" in " ".join(ran[0]) and "--project" in ran[1]
    assert ran[0] is not ran[1]
    assert ("--words" in ran[1]) and ran[1][ran[1].index("--words") + 1] == str(words)


def test_editar_project_only_reaproveita_palavras_existentes(tmp_path, monkeypatch):
    words = _setup(tmp_path, monkeypatch)
    words.parent.mkdir(parents=True)
    words.write_text("[]")
    ran = []
    monkeypatch.setattr(command.subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or type("R", (), {"returncode": 0})())
    args = command.build_parser().parse_args(["editar", "Aula", "--project-only"])
    assert command.cmd_editar(_Ctx(), args) == 0
    assert len(ran) == 1 and "--project" in ran[0]


def test_manifesto_lista_editar():
    manifest = json.loads((ROOT / "redemoinho-extension.json").read_text(encoding="utf-8"))
    teach = manifest["commands"]["teach"]
    assert "editar" in teach["subcommands"]
    assert "<aula>" in teach["args"]["editar"]
    assert "--project-only" in teach["args"]["editar"]


def test_drop_ranges_tira_a_repeticao_e_divide_o_trecho():
    from post import polish  # noqa: E402

    assert polish.drop_ranges([(0, 10), (20, 30)], [(4, 6), (25, 40)]) == [(0, 4), (6, 10), (20, 25)]
    assert polish.drop_ranges([(0, 10)], []) == [(0, 10)]
    assert polish.drop_ranges([(0, 10)], [(-1, 11)]) == []


def test_editar_passa_cortes_json_da_aula(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    (tmp_path / "scripts" / "aula" / "cortes.json").write_text("[[1, 2]]")
    ran = []
    monkeypatch.setattr(command.subprocess, "run", lambda cmd, *a, **k: ran.append(cmd) or type("R", (), {"returncode": 0})())
    args = command.build_parser().parse_args(["editar", "Aula"])
    assert command.cmd_editar(_Ctx(), args) == 0
    assert ran[1][ran[1].index("--cuts") + 1] == str(tmp_path / "scripts" / "aula" / "cortes.json")


def test_trim_edges_tira_o_antes_da_primeira_e_o_depois_da_ultima_palavra():
    from post import polish  # noqa: E402

    words = [{"start": 35.0, "end": 36.0}, {"start": 90.0, "end": 91.0}]
    assert polish.trim_edges([(0, 50), (60, 100)], words) == [(34.5, 50), (60, 92.0)]
    assert polish.trim_edges([(0, 50)], None) == [(0, 50)]


def test_drop_mute_tira_lasca_sem_voz_de_qualquer_tamanho():
    from post import polish  # noqa: E402

    words = [{"start": 5.0, "end": 6.0}]
    assert polish.drop_mute([(0, 0.3), (4, 8), (20, 40)], words) == [(4, 8)]
    assert polish.drop_mute([(0, 0.3)], None) == [(0, 0.3)]
