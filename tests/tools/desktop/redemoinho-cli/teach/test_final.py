"""`teach final`: recusa entrada incompleta, corrige a legenda e monta o texto de publicação."""
import importlib.util
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
spec = importlib.util.spec_from_file_location("teach_final", ROOT / "tools/desktop/redemoinho-cli/teach/post/final.py")
final = importlib.util.module_from_spec(spec)
spec.loader.exec_module(final)

PUB = {"titulo": "T", "descricao": "D", "tags": ["a"], "capitulos": [[0, "Início"], [75, "Meio"]],
       "thumb": {"texto": "x", "tempos": [1]}}


def test_publicacao_completa_passa_e_incompleta_diz_o_que_falta():
    assert final.check_publication(PUB, 100) == []
    assert "falta `titulo`" in final.check_publication({**PUB, "titulo": ""}, 100)
    assert final.check_publication(PUB, 60)  # capítulo além do fim


def test_glossario_corrige_as_palavras():
    words = final.fix_words([{"word": " Cloud"}, {"word": " DeepSeq,"}], [["\\bCloud\\b", "Claude"],
                                                                        ["\\bDeepSe[qc]\\b", "DeepSeek"]])
    assert [w["word"] for w in words] == [" Claude", " DeepSeek,"]


def test_texto_de_publicacao_tem_capitulos_no_formato_do_youtube():
    text = final.publication_text(PUB, "v.mp4", "l.srt", ["t.png"])
    assert "0:00 Início\n1:15 Meio" in text
