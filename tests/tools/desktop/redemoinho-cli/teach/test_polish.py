import json
import xml.etree.ElementTree as ET
import importlib.util
from pathlib import Path

_path = Path(__file__).resolve().parents[5] / "tools/desktop/redemoinho-cli/teach/post/polish.py"
_spec = importlib.util.spec_from_file_location("polish", _path)
polish = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(polish)


def test_pausa_longa_vira_pause_keep():
    segs = polish.keep_segments([(10.0, 13.0)], 20.0, 1.0, 0.5)
    assert segs == [(0.0, 10.25), (12.75, 20.0)]
    assert sum(b - a for a, b in segs) == 20.0 - 3.0 + 0.5


def test_pausa_curta_fica_intacta():
    assert polish.keep_segments([(5.0, 5.8)], 10.0, 1.0, 0.5) == [(0.0, 10.0)]


def test_pausa_no_inicio():
    assert polish.keep_segments([(0.0, 2.0)], 10.0, 1.0, 0.5) == [(0.0, 0.25), (1.75, 10.0)]


def test_start_descarta_o_comeco():
    assert polish.keep_segments([(6.0, 11.0)], 20.0, 1.0, 0.5, start=9.0) == [(9.0, 9.25), (10.75, 20.0)]


def test_codec_args_preview_e_final():
    video, audio = polish.codec_args(True)
    assert video[-1] == "30" and audio == ["-c:a", "aac", "-b:a", "192k"]
    assert polish.codec_args(False)[0][-1] == "60"


def test_projeto_aponta_para_a_gravacao_e_corta_os_trechos(monkeypatch):
    monkeypatch.setattr(polish, "duration_of",
                        lambda path: 4.0 if str(path).endswith("vin.mp4") else 100.0)
    monkeypatch.setattr(polish, "video_profile",
                        lambda path: (1920, 1080, 30, 1) if str(path).endswith("vin.mp4")
                        else (1920, 1080, 60, 1))
    xml = polish.project_xml("/v/take.mp4", [(1.0, 2.0), (3.0, 3.5)], "/v/vin.mp4",
                             1920, 1080, 60, 1, title="Introdução")
    assert '<property name="resource">/v/take.mp4</property>' in xml
    assert '<property name="resource">/v/vin.mp4</property>' in xml
    assert '<entry producer="vignette" in="0" out="239"/>' in xml  # vinheta de 4 s a 60 fps
    assert '<entry producer="take" in="60" out="119"/>' in xml
    assert '<entry producer="take" in="180" out="209"/>' in xml
    assert '<tractor id="final_tractor" in="0" out="329">' in xml
    assert '<playlist id="main_bin">' in xml
    assert '<property name="kdenlive:docproperties.version">1.1</property>' in xml
    assert "kdenlive:uuid" in xml
    assert "kdenlive:audio_track" in xml  # a trilha de áudio é declarada como áudio
    assert '<track hide="video" producer="playlist1"/>' in xml
    assert "vidstab" not in xml and "loudnorm" not in xml  # projeto não carrega filtro


def test_projeto_agrupa_video_e_audio_e_a_vinheta_sai_inteira(monkeypatch):
    monkeypatch.setattr(polish, "duration_of", lambda path: 4.0 if "vin" in str(path) else 10.0)
    xml = polish.project_xml("/v/take.mp4", [(1.0, 2.0), (3.0, 3.5)], "/v/vin.mp4", 1920, 1080, 60, 1)
    root = ET.fromstring(xml)
    # MLT counts the length in project frames: 4 s at 60 fps, or the Morse of the vignette is cut
    chain = next(c for c in root.iter("chain") if c.get("id") == "vignette")
    assert chain.get("out") == "239" and chain.find("property[@name='length']").text == "240"
    text = next(p.text for p in root.iter("property") if p.get("name", "").endswith(".groups"))
    pairs = [[leaf["data"] for leaf in group["children"]] for group in json.loads(text)]
    assert pairs == [["0:0:-1", "1:0:-1"], ["0:240:-1", "1:240:-1"], ["0:300:-1", "1:300:-1"]]
