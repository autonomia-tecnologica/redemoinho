import pytest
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


@pytest.fixture(autouse=True)
def _sem_arquivos_reais(monkeypatch):
    """Os testes usam caminhos de mentira: sonda, tamanho e hash dos arquivos ficam falsos."""
    video = {"r_frame_rate": "60/1", "width": 1920, "height": 1080}
    monkeypatch.setattr(polish, "probe_streams", lambda path: ([("meta.media.nb_streams", 2)], video))
    monkeypatch.setattr(polish, "file_size", lambda path: 1234)
    monkeypatch.setattr(polish, "file_hash", lambda path: "0" * 32)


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
    root = ET.fromstring(xml)
    video = [(e.get("producer"), e.get("in"), e.get("out"))
             for e in root.find("./playlist[@id='playlist0']").findall("entry")]
    assert video == [("vignette", "0", "239"), ("take", "60", "119"), ("take", "180", "209")]  # vinheta 4 s a 60 fps
    audio = [(e.get("producer"), e.get("in"), e.get("out"))
             for e in root.find("./playlist[@id='playlist2']").findall("entry")]
    assert audio == [("chain0", "0", "239"), ("chain1", "60", "119"), ("chain1", "180", "209")]
    assert root.find("./tractor[@id='tractor3']").get("out") == "329"
    bin_clips = [e.get("producer") for e in root.find("./playlist[@id='main_bin']").findall("entry")]
    assert bin_clips == ["take", "vignette", "tractor2"]  # o bin lista os clips do projeto
    assert '<playlist id="main_bin">' in xml
    assert '<property name="kdenlive:docproperties.version">1.1</property>' in xml
    assert "kdenlive:uuid" in xml
    assert "kdenlive:audio_track" in xml  # a trilha de áudio é declarada como áudio
    assert '<track hide="video" producer="playlist2"/>' in xml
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


def _words(*items):
    return [{"start": a, "end": b, "word": " x"} for a, b in items]


def test_keep_words_tira_trecho_pequeno_sem_fala():
    # sils de 1s colados: base = [(0.0, 0.5), (1.0, 1.5), (2.0, 20.0)]
    sils = [(0.25, 1.25), (1.25, 2.25)]
    base = polish.keep_segments(sils, 20.0, 1.0, 0.5, 0.0)
    assert base == [(0.0, 0.5), (1.0, 1.5), (2.0, 20.0)]
    kept = polish.keep_words(sils, 20.0, 1.0, 0.5, 0.0, _words((2.74, 19.9)))
    assert kept == [(2.0, 20.0)]
    # a fala em 1.3 cobrindo o trecho 1.0-1.5 segura esse trecho
    kept = polish.keep_words(sils, 20.0, 1.0, 0.5, 0.0, _words((1.3, 1.4), (2.74, 19.9)))
    assert (1.0, 1.5) in kept and (0.0, 0.5) not in kept


def test_keep_words_mantem_trecho_grande_sem_fala():
    # 0-1.25 fala, 1.25-1.75 pausa, 1.75-5.75 fala longa sem transcrição (fica), 5.75-6.25 pausa, 6.25-10
    sils = [(1.0, 1.5), (5.5, 6.0)]
    words = _words((0.0, 0.9), (9.0, 9.9))
    kept = polish.keep_words(sils, 10.0, 1.0, 0.5, 0.0, words)
    assert kept == polish.keep_segments(sils, 10.0, 1.0, 0.5, 0.0)
    assert any(b - a > 3.0 for a, b in kept)


def test_keep_words_sem_transcricao_so_corta_pausas():
    sils = [(1.0, 2.0)]
    base = polish.keep_segments(sils, 10.0, 1.0, 0.5, 0.0)
    assert polish.keep_words(sils, 10.0, 1.0, 0.5, 0.0, None) == base


def test_keep_words_preserva_borda_com_palavra():
    # o trecho 0-1.25 e o 1.75-20; o grande 1.75-20 fica mesmo como silêncio; o curto fica se tocado
    sils = [(1.0, 2.0)]
    base = polish.keep_segments(sils, 20.0, 1.0, 0.5, 0.0)
    assert base == [(0.0, 1.25), (1.75, 20.0)]
    assert polish.keep_words(sils, 20.0, 1.0, 0.5, 0.0, _words((0.0, 1.0))) == base
    # 1.25s > 1.0 não é mais "pequeno": quem decide é o corte de pausas, não a transcrição
    assert polish.keep_words(sils, 20.0, 1.0, 0.5, 0.0, _words((3.0, 9.0))) == base


def test_keep_words_carrega_words_json(tmp_path):
    path = tmp_path / "w.json"
    path.write_text(json.dumps(_words((0.1, 0.5))) + "\n")
    assert polish.load_words(path) == _words((0.1, 0.5))


def test_projeto_tem_guia_de_exemplo(monkeypatch):
    monkeypatch.setattr(polish, "duration_of", lambda path: 4.0 if "vin" in str(path) else 10.0)
    xml = polish.project_xml("/v/take.mp4", [(1.0, 2.0)], "/v/vin.mp4", 1920, 1080, 60, 1)
    prop = ET.fromstring(xml).find(".//property[@name='kdenlive:sequenceproperties.guides']")
    guides = json.loads(prop.text)
    assert guides[0]["duration"] == 0
    assert guides and guides[0]["comment"].startswith("ANIM inicio")
    assert 240 <= guides[0]["pos"] <= 240 + 60


def _chaves(root):
    import re
    out = set()
    for e in root.iter():
        if e.tag == "property":
            nome = re.sub(r"\d+", "N", e.get("name"))
            if not nome.startswith(("meta.attr", "meta.media", "kdenlive:docproperties.layout")):
                out.add("property " + nome)
        else:
            out.add(e.tag + " " + ",".join(sorted(k for k in e.attrib if not (e.tag == "mlt" and k in ("title", "root")))))
    return out


def test_projeto_tem_a_mesma_estrutura_de_um_arquivo_salvo_pelo_kdenlive(monkeypatch):
    """O golden é o conjunto de elementos, atributos e propriedades de um .kdenlive salvo pelo
    Kdenlive 26.08; o gerador não pode ficar com menos (aviso de clips corrigidos) nem com mais."""
    monkeypatch.setattr(polish, "duration_of", lambda path: 4.0 if "vin" in str(path) else 10.0)
    golden = set(json.loads((Path(__file__).parent / "kdenlive_golden_keys.json").read_text()))
    xml = polish.project_xml("/v/take.mp4", [(1.0, 2.0), (3.0, 3.5)], "/v/vin.mp4", 1920, 1080, 60, 1,
                             root="/v")
    gerado = _chaves(ET.fromstring(xml))
    assert golden - gerado == set(), "falta no gerado"
    assert gerado - golden == set(), "sobra no gerado"


def test_clips_da_timeline_apontam_para_clips_do_bin_pelo_control_uuid(monkeypatch):
    """Regra de `meltBuilder.cpp` do Kdenlive: o `kdenlive:control_uuid` de cada clip da timeline tem
    que estar entre os dos clips da `main_bin`; senão ele avisa "incorrect bin reference found and
    recovered" (um aviso por trilha de áudio, porque a cópia de áudio é outro `chain`)."""
    monkeypatch.setattr(polish, "duration_of", lambda path: 4.0 if "vin" in str(path) else 10.0)
    root = ET.fromstring(polish.project_xml("/v/take.mp4", [(1.0, 2.0), (3.0, 3.5)], "/v/vin.mp4",
                                            1920, 1080, 60, 1))

    def control(element):
        return next((p.text for p in element.findall("property")
                     if p.get("name") == "kdenlive:control_uuid"), None)

    producers = {e.get("id"): e for e in root if e.tag in ("chain", "producer", "tractor")}
    bin_uuids = {control(producers[e.get("producer")]) for e in root.find("./playlist[@id='main_bin']").findall("entry")}
    assert None not in bin_uuids
    for playlist in ("playlist0", "playlist2"):
        for entry in root.find(f"./playlist[@id='{playlist}']").findall("entry"):
            uuid_ = control(producers[entry.get("producer")])
            assert uuid_ in bin_uuids, f"{playlist}: {entry.get('producer')} fora do bin"
            kid = next(p.text for p in entry.findall("property") if p.get("name") == "kdenlive:id")
            assert kid == next(p.text for p in producers[entry.get("producer")].findall("property")
                               if p.get("name") == "kdenlive:id")
