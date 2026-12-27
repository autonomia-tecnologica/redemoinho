"""Testes do daemon de alertas do desktop: bin/alerts-daemon.py (sec-094, sec-097).

Relógio, notify, leitura da configuração e da central são injetados; nada toca rede real, SSH nem o
D-Bus. O caso do incidente (chave SSH apagada, "NAS sem sinal" falso) é coberto: sem SSH no daemon,
e falha de credencial vira aviso de fonte, nunca máquina fora do ar.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/desktop/test_alerts_daemon.py
"""

from __future__ import annotations

import ast
import importlib.util
import json
import ssl
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[6]
BIN = ROOT / "ansible" / "files" / "trusted-device" / "bin"
DAEMON = BIN / "alerts-daemon.py"
_spec = importlib.util.spec_from_file_location("alerts_daemon", DAEMON)
ad = importlib.util.module_from_spec(_spec)
sys.modules["alerts_daemon"] = ad
_spec.loader.exec_module(ad)


class Clock:
    def __init__(self, t: float = 1_800_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, s: float) -> None:
        self.t += s


class Recorder:
    def __init__(self):
        self.calls: list[tuple[str, str, bool]] = []

    def __call__(self, title: str, body: str, urgent: bool) -> None:
        self.calls.append((title, body, urgent))

    def titles(self) -> list[str]:
        return [c[0] for c in self.calls]


def iso(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def alert(ident: str, since: float, title: str = "Agente nas sem sinal",
          severity: str = "critical") -> dict:
    return {"id": ident, "since": iso(since), "title": title, "message": "m", "severity": severity}


def ok(alerts: list[dict], bus: str = "ok") -> dict:
    return {"alerts": alerts, "bus": bus}


def msg_line(title: str = "Teste", text: str = "Chegou", seq: str | None = None,
             event: str = "message", priority: int | None = None) -> str:
    d = {"id": "x", "time": 1, "event": event, "topic": "publico", "title": title, "message": text}
    if seq is not None:
        d["sequence_id"] = seq
    if priority is not None:
        d["priority"] = priority
    return json.dumps(d) + "\n"


# ------------------------------------------------------------------ sem SSH (sec-094)


def test_daemon_nao_chama_ssh_nem_usa_chave():
    source = DAEMON.read_text(encoding="utf-8")
    tree = ast.parse(source)
    strings = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
               and isinstance(node.value, str)}
    assert "ssh" not in strings and "sshfs" not in strings and "scp" not in strings
    for marker in (".ssh/", "id_ed25519", "id_rsa", "SSH_AUTH_SOCK", "ssh-agent", "BatchMode"):
        assert marker not in source, marker
    assert not hasattr(ad, "SSH_CMD") and not hasattr(ad, "REMOTE_CMD")


def test_unit_nao_depende_de_ssh():
    unit = (ROOT / "ansible/files/trusted-device/systemd/alerts-daemon.service").read_text(encoding="utf-8")
    directives = [line for line in unit.splitlines() if line.strip() and not line.startswith("#")]
    assert not any("ssh" in line.lower() for line in directives)


# ------------------------------------------------------------------ vigia da fonte (sec-097)


def test_credencial_recusada_avisa_fonte_uma_vez_e_nunca_maquina_fora():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    for _ in range(30):  # 30 min de 401
        central.on_central(ad.AUTH, "HTTP 401")
        c.advance(60)
    assert rec.titles() == ["Central de alertas: fonte indisponível"]
    title, body, urgent = rec.calls[0]
    assert urgent is False
    assert "Não é máquina fora do ar" in body
    assert not any("sem sinal" in t.lower() or "fora do ar" in t.lower() for t in rec.titles())


def test_configuracao_ausente_e_aviso_de_fonte(tmp_path):
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    loader = lambda: ad.load_central(tmp_path)  # noqa: E731 (pasta vazia: sem url nem certificado)
    assert ad.poll_central(central, loader=loader, fetch=pytest.fail) == ad.CONFIG
    assert ad.poll_central(central, loader=loader, fetch=pytest.fail) == ad.CONFIG
    assert rec.titles() == ["Central de alertas: fonte indisponível"]
    assert "configuração ausente" in rec.calls[0][1]


def test_central_sem_resposta_espera_15_min_e_avisa_uma_vez():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    central.on_central(ad.UNREACHABLE, "ConnectionRefusedError")
    c.advance(ad.UNREACHABLE_GRACE - 1)
    central.on_central(ad.UNREACHABLE, "ConnectionRefusedError")
    assert rec.calls == []  # blink curto não avisa
    c.advance(2)
    central.on_central(ad.UNREACHABLE, "ConnectionRefusedError")
    c.advance(600)
    central.on_central(ad.UNREACHABLE, "ConnectionRefusedError")
    assert rec.titles() == ["Central de alertas inacessível"]
    assert rec.calls[0][2] is False
    assert "vigia da VPS" in rec.calls[0][1]


def test_volta_avisa_so_se_a_falha_foi_avisada():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    central.on_central(ad.UNREACHABLE, "x")
    central.on_central(ad.OK, ok([]))
    assert rec.calls == []  # falha curta, ninguém soube, ninguém precisa saber da volta
    central.on_central(ad.AUTH, "HTTP 403")
    central.on_central(ad.OK, ok([]))
    assert rec.titles() == ["Central de alertas: fonte indisponível", "Central de alertas voltou"]


def test_central_sem_barramento_avisa_fonte_depois_de_15_min_e_ainda_entrega_alertas():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    central.on_central(ad.OK, ok([], bus="stale"))
    c.advance(ad.UNREACHABLE_GRACE + 1)
    central.on_central(ad.OK, ok([alert("b1", c(), "Agente vps sem sinal")], bus="stale"))
    central.on_central(ad.OK, ok([], bus="stale"))
    assert rec.titles() == ["Central de alertas sem barramento", "Agente vps sem sinal"]
    assert "Não é máquina fora do ar" in rec.calls[0][1]
    central.on_central(ad.OK, ok([]))
    assert rec.titles()[-1] == "Central de alertas voltou"


def test_troca_de_credencial_para_rede_avisa_cada_tipo_uma_vez():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    central.on_central(ad.AUTH, "HTTP 401")
    central.on_central(ad.UNREACHABLE, "TimeoutError")
    c.advance(ad.UNREACHABLE_GRACE + 1)
    central.on_central(ad.UNREACHABLE, "TimeoutError")
    assert rec.titles() == ["Central de alertas: fonte indisponível", "Central de alertas inacessível"]


# ------------------------------------------------------------------ alertas da central


def test_primeira_leitura_nao_inunda_e_notifica_so_o_recente():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    old = alert("a-old", c() - 3 * 3600, title="Velho")
    recent = alert("a-new", c() - 60, title="Agente vps sem sinal")
    central.on_central(ad.OK, ok([recent, old]))
    assert rec.titles() == ["Agente vps sem sinal"]
    assert rec.calls[0][2] is True  # critical


def test_alerta_novo_notifica_uma_vez_e_info_nao_e_urgente():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    central.on_central(ad.OK, ok([]))
    c.advance(60)
    down = alert("a1", c(), "Agente nas sem sinal")
    central.on_central(ad.OK, ok([down]))
    central.on_central(ad.OK, ok([down]))
    c.advance(600)
    up = alert("a2", c(), "Agente nas voltou", severity="info")
    central.on_central(ad.OK, ok([up, down]))
    assert rec.titles() == ["Agente nas sem sinal", "Agente nas voltou"]
    assert [call[2] for call in rec.calls] == [True, False]


def test_alerta_antigo_que_chega_depois_da_primeira_leitura_notifica():
    c, rec = Clock(), Recorder()
    central = ad.Central(rec, clock=c)
    central.on_central(ad.OK, ok([]))
    central.on_central(ad.OK, ok([alert("late", c() - 7200, "Atrasado")]))
    assert rec.titles() == ["Atrasado"]


def test_alerta_sem_id_ou_malformado_nao_derruba():
    central = ad.Central(Recorder(), clock=Clock())
    central.on_central(ad.OK, ok([{"title": "sem id"}, {"id": "x", "since": "ontem"}]))


# ------------------------------------------------------------------ leitura real da central


def test_fetch_classifica_401_como_credencial(monkeypatch):
    import urllib.error

    def boom(*_a, **_k):
        raise urllib.error.HTTPError("https://c/api/alerts", 401, "x", {}, None)

    monkeypatch.setattr(ad.urllib.request, "urlopen", boom)
    config = ad.CentralConfig("https://c", ssl.create_default_context())
    assert ad.fetch_alerts(config) == (ad.AUTH, "HTTP 401")


def test_fetch_classifica_tls_como_credencial_e_rede_como_inacessivel(monkeypatch):
    import urllib.error

    config = ad.CentralConfig("https://c", ssl.create_default_context())
    monkeypatch.setattr(ad.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(ssl.SSLError("alert")))
    assert ad.fetch_alerts(config)[0] == ad.AUTH
    monkeypatch.setattr(ad.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(
                            urllib.error.URLError(ConnectionRefusedError())))
    assert ad.fetch_alerts(config)[0] == ad.UNREACHABLE
    monkeypatch.setattr(ad.urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(
                            urllib.error.HTTPError("u", 502, "x", {}, None)))
    assert ad.fetch_alerts(config) == (ad.UNREACHABLE, "HTTP 502")


def test_fetch_le_alertas_e_barramento(monkeypatch):
    import io

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    body = json.dumps({"alerts": [{"id": "a"}, "lixo"], "bus": "stale"}).encode()
    monkeypatch.setattr(ad.urllib.request, "urlopen", lambda *a, **k: Resp(body))
    config = ad.CentralConfig("https://c", ssl.create_default_context())
    assert ad.fetch_alerts(config) == (ad.OK, {"alerts": [{"id": "a"}], "bus": "stale"})


def test_load_central_exige_https_e_certificado(tmp_path):
    (tmp_path / "url").write_text("http://api.exemplo\n")
    with pytest.raises(ad.ConfigError):
        ad.load_central(tmp_path)
    (tmp_path / "url").write_text("https://api.exemplo\n")
    with pytest.raises(ad.ConfigError, match="client.pem"):
        ad.load_central(tmp_path)


# ------------------------------------------------------------------ tópico de fora


def test_parse_ignora_open_keepalive_e_linha_vazia():
    assert ad.parse_line(json.dumps({"event": "open"})) is None
    assert ad.parse_line(json.dumps({"event": "keepalive"})) is None
    assert ad.parse_line("") is None
    assert ad.parse_line("não é json") is None


def test_parse_mensagem_usa_sequence_id_ou_titulo_texto():
    m = ad.parse_line(msg_line(seq="abc"))
    assert m is not None and m.key == "seq:abc"
    m2 = ad.parse_line(msg_line(title="T", text="X"))
    assert m2 is not None and m2.key == "tt:T\nX"


def test_dedupe_mesma_chave_em_10_min_aparece_uma_vez():
    c = Clock()
    d = ad.Dedupe(c)
    assert d.fresh("seq:1") is True
    c.advance(60)
    assert d.fresh("seq:1") is False
    c.advance(ad.DEDUPE_WINDOW)
    assert d.fresh("seq:1") is True


def test_topico_de_fora_dedupe_e_prioridade():
    rec = Recorder()
    central = ad.Central(rec, clock=Clock())
    central.on_public(ad.parse_line(msg_line(seq="F1", title="NAS fora do ar", priority=4)))
    central.on_public(ad.parse_line(msg_line(seq="F1", title="NAS fora do ar", priority=4)))
    central.on_public(ad.parse_line(msg_line(seq="F2", title="NAS voltou", priority=3)))
    assert rec.titles() == ["NAS fora do ar", "NAS voltou"]
    assert [call[2] for call in rec.calls] == [True, False]


@pytest.mark.parametrize("bad", ['{"event":"message"', "[]", "null"])
def test_linhas_malformadas_nao_derrubam(bad):
    assert ad.parse_line(bad) is None
