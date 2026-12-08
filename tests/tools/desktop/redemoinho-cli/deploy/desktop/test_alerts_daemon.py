"""Testes do daemon de alertas do desktop: bin/alerts-daemon.py.

Relógio e notify são injetados; nada toca rede, ssh nem o D-Bus.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop/test_alerts_daemon.py (venv de scratch; pytest não vem no sistema).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]

import pytest

BIN = ROOT / "ansible" / "files" / "desktop" / "bin"
_spec = importlib.util.spec_from_file_location("alerts_daemon", BIN / "alerts-daemon.py")
ad = importlib.util.module_from_spec(_spec)
sys.modules["alerts_daemon"] = ad
_spec.loader.exec_module(ad)


class Clock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, s: float) -> None:
        self.t += s


def msg_line(topic: str = "alerts", title: str = "Teste", text: str = "Chegou", seq: str | None = None,
             event: str = "message", priority: int | None = None) -> str:
    d = {"id": "x", "time": 1, "event": event, "topic": topic, "title": title, "message": text}
    if seq is not None:
        d["sequence_id"] = seq
    if priority is not None:
        d["priority"] = priority
    return json.dumps(d) + "\n"


class Recorder:
    def __init__(self):
        self.calls: list[tuple[str, str, bool]] = []

    def __call__(self, title: str, body: str, urgent: bool) -> None:
        self.calls.append((title, body, urgent))

    def titles(self) -> list[str]:
        return [c[0] for c in self.calls]


# parse_line

def test_parse_ignora_open_keepalive_e_linha_vazia():
    assert ad.parse_line(json.dumps({"event": "open", "topic": "alerts"}), "nas") is None
    assert ad.parse_line(json.dumps({"event": "keepalive", "topic": "alerts"}), "nas") is None
    assert ad.parse_line("", "nas") is None
    assert ad.parse_line("não é json", "nas") is None


def test_parse_mensagem_usa_sequence_id_ou_titulo_texto():
    m = ad.parse_line(msg_line(seq="abc"), "nas")
    assert m is not None and m.key == "seq:abc" and m.topic == "alerts"
    m2 = ad.parse_line(msg_line(title="T", text="X"), "nas")
    assert m2 is not None and m2.key == "tt:T\nX"


def test_parse_prioridade_padrao_e_alta():
    assert ad.parse_line(msg_line(priority=5), "nas").priority == 5
    assert ad.parse_line(msg_line(), "nas").priority == 3


def test_heartbeat_so_do_nas():
    assert ad.parse_line(msg_line(topic="alerts-heartbeat"), "nas").is_heartbeat
    assert not ad.parse_line(msg_line(topic="alerts-heartbeat"), "publico").is_heartbeat
    assert not ad.parse_line(msg_line(topic="alerts"), "nas").is_heartbeat


# Dedupe

def test_dedupe_mesma_chave_em_10_min_aparece_uma_vez():
    c = Clock()
    d = ad.Dedupe(c)
    assert d.fresh("seq:1") is True
    c.advance(60)
    assert d.fresh("seq:1") is False
    c.advance(ad.DEDUPE_WINDOW)  # 10 min depois da primeira vista: a chave expira
    assert d.fresh("seq:1") is True


def test_dedupe_chaves_diferentes_passam():
    d = ad.Dedupe(Clock())
    assert d.fresh("seq:1") and d.fresh("seq:2")


# Vigia

def test_vigia_sem_heartbeat_em_15_min_avisa_uma_vez():
    c = Clock()
    v = ad.Vigia(c)
    c.advance(ad.SILENCE_LIMIT - 1)
    assert v.tick() == []
    c.advance(2)
    first = v.tick()
    assert [t for t, _, _ in first] == ["NAS sem sinal"]
    assert first[0][2] is True  # urgente
    c.advance(600)
    assert v.tick() == []  # uma vez só


def test_vigia_volta_a_responder_quando_heartbeat_chega():
    c = Clock()
    v = ad.Vigia(c)
    c.advance(ad.SILENCE_LIMIT + 1)
    v.tick()
    back = v.heartbeat()
    assert [t for t, _, _ in back] == ["NAS voltou a responder"]
    assert v.heartbeat() == []  # heartbeats normais não avisam
    c.advance(ad.SILENCE_LIMIT + 1)
    assert [t for t, _, _ in v.tick()] == ["NAS sem sinal"]  # de novo, uma vez


def test_vigia_heartbeat_regular_nunca_avisa():
    c = Clock()
    v = ad.Vigia(c)
    for _ in range(50):
        c.advance(300)  # o timer do NAS publica a cada 5 min
        assert v.heartbeat() == []
        assert v.tick() == []


def test_vigia_periodo_de_graca_no_start():
    c = Clock()
    v = ad.Vigia(c)
    c.advance(ad.SILENCE_LIMIT - 60)
    assert v.tick() == []


# Central: as regras do APK, de ponta a ponta

def test_mesmo_sequence_id_duas_vezes_notifica_uma():
    rec = Recorder()
    c = Clock()
    central = ad.Central(rec, clock=c)
    central.on_msg(ad.parse_line(msg_line(seq="A1"), "nas"))
    c.advance(30)
    central.on_msg(ad.parse_line(msg_line(seq="A1"), "nas"))
    assert rec.titles() == ["Teste"]


def test_heartbeat_nunca_vira_notificacao():
    rec = Recorder()
    central = ad.Central(rec, clock=Clock())
    central.on_msg(ad.parse_line(msg_line(topic="alerts-heartbeat", title="heartbeat", text="hb"), "nas"))
    assert rec.calls == []


def test_topico_de_fora_notifica_e_dedupe_vale_entre_fontes():
    rec = Recorder()
    central = ad.Central(rec, clock=Clock())
    central.on_msg(ad.parse_line(msg_line(topic="publico", seq="F1", title="NAS fora"), "publico"))
    central.on_msg(ad.parse_line(msg_line(topic="alerts", seq="F1", title="NAS fora"), "nas"))
    assert rec.titles() == ["NAS fora"]


def test_prioridade_alta_vira_urgente():
    rec = Recorder()
    central = ad.Central(rec, clock=Clock())
    central.on_msg(ad.parse_line(msg_line(seq="P1", priority=5), "nas"))
    central.on_msg(ad.parse_line(msg_line(seq="P2", priority=3), "nas"))
    assert [c[2] for c in rec.calls] == [True, False]


def test_sem_heartbeat_central_avisa_nas_sem_sinal_e_volta():
    rec = Recorder()
    c = Clock()
    central = ad.Central(rec, clock=c)
    c.advance(ad.SILENCE_LIMIT + 1)
    central.tick()
    central.tick()
    assert rec.titles() == ["NAS sem sinal"]
    central.on_msg(ad.parse_line(msg_line(topic="alerts-heartbeat", text="hb"), "nas"))
    assert rec.titles() == ["NAS sem sinal", "NAS voltou a responder"]


def test_heartbeat_de_fora_nao_conta_como_sinal_do_nas():
    rec = Recorder()
    c = Clock()
    central = ad.Central(rec, clock=c)
    c.advance(ad.SILENCE_LIMIT + 1)
    central.on_msg(ad.parse_line(msg_line(topic="alerts-heartbeat"), "publico"))  # vira alerta comum, não heartbeat
    central.tick()
    assert rec.titles() == ["Teste", "NAS sem sinal"]


# Segurança: o token não entra no comando local nem no REMOTE_CMD como valor

def test_token_nao_aparece_no_comando_local():
    joined = " ".join(ad.SSH_CMD)
    assert "tk_" not in joined
    assert "desktop.token" in ad.REMOTE_CMD  # o arquivo é lido no NAS
    assert "-K -" in ad.REMOTE_CMD  # o header vai pela entrada padrão do curl


@pytest.mark.parametrize("bad", ['{"event":"message"', "[]", "null"])
def test_linhas_malformadas_nao_derrubam(bad):
    assert ad.parse_line(bad, "nas") is None
