"""Vigias do NAS e da VPS (): watch-nas.sh (VPS) e watch-vps.sh (NAS), com stubs.

Os stubs são arquivos de controle numa pasta temporária: o headscale (JSON de nós), o tailscale (ping ok ou
não), o curl (health da VPS e envio ao ntfy). O envio ao ntfy é registrado num log; o tópico tem de ir pelo
stdin do curl, nunca em argv. Cobre: ok->falha (1 falha não avisa, 2 avisam), falha->ok (voltou), falha
repetida não reavisa, envio que falha é refeito, --dry-run não publica nem grava estado.

Rodar: pytest hosts/vps/scripts/tests  (ou: python3 -m unittest discover -s hosts/vps/scripts/tests -p 'test_watch*.py')
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WATCH_NAS = REPO / "hosts" / "vps" / "host" / "bin" / "watch-nas.sh"
WATCH_VPS = REPO / "hosts" / "nas" / "bin" / "watch-vps.sh"
TOPIC = "topico-de-teste-nao-real-123"

CURL_STUB = """#!/usr/bin/env bash
# Stub do curl: envio (com -K, config por stdin) ou health (a última arg é a URL).
if [[ " $* " == *" -K "* ]]; then
  cat > "$LOG.stdin"
  echo "PUB $*" >> "$LOG"
  [[ -e "$PUB_FAIL" ]] && exit 22
  exit 0
fi
url="${@: -1}"
echo "CHECK $url" >> "$LOG"
if [[ "$url" == *"vpn."* && -e "$VPN_DOWN" ]]; then exit 22; fi
if [[ "$url" == *"auth."* && -e "$AUTH_DOWN" ]]; then exit 22; fi
exit 0
"""

HS_STUB = """#!/usr/bin/env bash
cat "$HS_JSON"
"""

TS_STUB = """#!/usr/bin/env bash
# Stub do `tailscale ping`: ok se TS_UP existir.
[[ -e "$TS_UP" ]] && exit 0
exit 1
"""


def _nodes(nas_online: bool) -> str:
    # Formato real do `headscale nodes list -o json` (0.29): a tag vem em "tags" (lista).
    return json.dumps([
        {"name": "nas", "online": nas_online, "tags": ["tag:homenas"]},
        {"name": "desktop", "online": True, "tags": ["tag:homedesktop"]},
        {"name": "vps", "online": True, "tags": ["tag:proxy"]},
    ])


@unittest.skipUnless(shutil.which("jq") and shutil.which("bash"), "precisa de jq e bash")
class WatchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="watch-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "log"
        self.state = self.tmp / "state"
        self.topic = self.tmp / "public-topic"
        self.topic.write_text(TOPIC + "\n", encoding="utf-8")
        self.now = 1_000_000
        self.flags = {n: self.tmp / n for n in ("PUB_FAIL", "VPN_DOWN", "AUTH_DOWN", "TS_UP")}
        self.hs_json = self.tmp / "nodes.json"
        self.hs_json.write_text(_nodes(True), encoding="utf-8")
        self.flags["TS_UP"].touch()
        self._stub("curl", CURL_STUB)
        self._stub("hs", HS_STUB)
        self._stub("ts", TS_STUB)

    def _stub(self, name: str, body: str) -> None:
        p = self.bin / name
        p.write_text(body, encoding="utf-8")
        p.chmod(0o755)

    def _env(self) -> dict[str, str]:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LOG": str(self.log),
            "HS_JSON": str(self.hs_json),
            "TS_UP": str(self.flags["TS_UP"]),
            "PUB_FAIL": str(self.flags["PUB_FAIL"]),
            "VPN_DOWN": str(self.flags["VPN_DOWN"]),
            "AUTH_DOWN": str(self.flags["AUTH_DOWN"]),
            "STATE_DIR": str(self.state),
            "TOPIC_FILE": str(self.topic),
            "NTFY_URL": "https://ntfy.test",
            "NEED_FAILS": "2",
            "NOW": str(self.now),
        }
        return env

    def run_watch(self, script: Path, extra: dict[str, str] | None = None, *args: str,
                  tick: int = 120) -> subprocess.CompletedProcess:
        self.now += tick
        env = self._env()
        env["NOW"] = str(self.now)
        env["CURL"] = str(self.bin / "curl")
        env["JQ"] = shutil.which("jq") or "jq"
        if script == WATCH_NAS:
            env["HEADSCALE_CMD"] = str(self.bin / "hs")
            env["TS_CMD"] = str(self.bin / "ts")
        if extra:
            env.update(extra)
        return subprocess.run(["bash", str(script), *args], env=env, capture_output=True, text=True,
                              timeout=60)

    def pubs(self) -> list[str]:
        if not self.log.exists():
            return []
        return [ln for ln in self.log.read_text(encoding="utf-8").splitlines() if ln.startswith("PUB ")]

    def clear_log(self) -> None:
        if self.log.exists():
            self.log.unlink()

    def set_nas(self, up: bool) -> None:
        if up:
            self.flags["TS_UP"].touch()
            self.hs_json.write_text(_nodes(True), encoding="utf-8")
        else:
            self.flags["TS_UP"].unlink(missing_ok=True)
            self.hs_json.write_text(_nodes(False), encoding="utf-8")

    def assert_topic_not_in_args(self) -> None:
        for ln in self.pubs():
            self.assertNotIn(TOPIC, ln, "o tópico não pode ir em argv")
        self.assertTrue(self.log.with_name(self.log.name + ".stdin").exists())
        self.assertIn(TOPIC, self.log.with_name(self.log.name + ".stdin").read_text(encoding="utf-8"))


class WatchNasTest(WatchTest):
    def test_uma_falha_nao_avisa_duas_avisam(self) -> None:
        self.set_nas(False)
        r = self.run_watch(WATCH_NAS)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.pubs(), [])
        r = self.run_watch(WATCH_NAS)
        self.assertEqual(r.returncode, 0, r.stderr)
        pubs = self.pubs()
        self.assertEqual(len(pubs), 1)
        self.assertIn("NAS fora do ar", pubs[0])
        self.assertIn("X-Sequence-ID: nas-down-", pubs[0])
        self.assertIn("Priority: high", pubs[0])
        self.assert_topic_not_in_args()

    def test_falha_repetida_nao_reavisa_e_volta_avisa(self) -> None:
        self.set_nas(False)
        self.run_watch(WATCH_NAS)
        self.run_watch(WATCH_NAS)
        self.run_watch(WATCH_NAS)
        self.assertEqual(len(self.pubs()), 1)
        self.set_nas(True)
        self.run_watch(WATCH_NAS)
        pubs = self.pubs()
        self.assertEqual(len(pubs), 2)
        self.assertIn("NAS voltou", pubs[1])
        self.assertIn("X-Sequence-ID: nas-up-", pubs[1])
        self.assertIn("Priority: default", pubs[1])

    def test_no_offline_no_headscale_conta_como_falha_mesmo_com_ping(self) -> None:
        self.hs_json.write_text(_nodes(False), encoding="utf-8")  # ping ainda responde
        self.run_watch(WATCH_NAS)
        self.run_watch(WATCH_NAS)
        self.assertEqual(len(self.pubs()), 1)

    def test_ping_sem_resposta_conta_como_falha(self) -> None:
        self.flags["TS_UP"].unlink()  # nó online no Headscale, mas sem ping
        self.run_watch(WATCH_NAS)
        self.run_watch(WATCH_NAS)
        self.assertEqual(len(self.pubs()), 1)
        self.assertIn("NAS fora do ar", self.pubs()[0])

    def test_envio_que_falha_e_refeito_na_proxima_rodada(self) -> None:
        self.set_nas(False)
        self.flags["PUB_FAIL"].touch()
        self.run_watch(WATCH_NAS)
        self.run_watch(WATCH_NAS)  # aviso tenta e falha: fica pendente
        self.assertEqual(len(self.pubs()), 1)
        self.flags["PUB_FAIL"].unlink()
        self.run_watch(WATCH_NAS)  # sem nova troca de estado: reenvia o pendente
        self.assertEqual(len(self.pubs()), 2)
        self.assertIn("NAS fora do ar", self.pubs()[1])
        self.run_watch(WATCH_NAS)  # já enviado: não reenvia
        self.assertEqual(len(self.pubs()), 2)

    def test_dry_run_nao_publica_nem_grava_estado(self) -> None:
        self.set_nas(False)
        self.state.mkdir()
        (self.state / "state").write_text("estado=ok\nfalhas=1\nqueda=0\npend=\npend_seq=\n", encoding="utf-8")
        before = (self.state / "state").read_text(encoding="utf-8")
        r = self.run_watch(WATCH_NAS, None, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("publicaria \"NAS fora do ar\"", r.stdout)
        self.assertEqual(self.pubs(), [])
        self.assertEqual((self.state / "state").read_text(encoding="utf-8"), before)


class WatchVpsTest(WatchTest):
    def test_vpn_fora_conta_e_avisa(self) -> None:
        self.flags["VPN_DOWN"].touch()
        self.run_watch(WATCH_VPS, {"DOMAIN": "example.test"})
        self.assertEqual(self.pubs(), [])
        self.run_watch(WATCH_VPS, {"DOMAIN": "example.test"})
        pubs = self.pubs()
        self.assertEqual(len(pubs), 1)
        self.assertIn("VPS fora do ar", pubs[0])
        self.assertIn("X-Sequence-ID: vps-down-", pubs[0])
        self.assert_topic_not_in_args()

    def test_auth_fora_conta_como_falha(self) -> None:
        self.flags["AUTH_DOWN"].touch()
        self.run_watch(WATCH_VPS, {"DOMAIN": "example.test"})
        self.run_watch(WATCH_VPS, {"DOMAIN": "example.test"})
        self.assertEqual(len(self.pubs()), 1)

    def test_volta_avisa_uma_vez(self) -> None:
        self.flags["VPN_DOWN"].touch()
        env = {"DOMAIN": "example.test"}
        self.run_watch(WATCH_VPS, env)
        self.run_watch(WATCH_VPS, env)
        self.flags["VPN_DOWN"].unlink()
        self.run_watch(WATCH_VPS, env)
        self.run_watch(WATCH_VPS, env)
        pubs = self.pubs()
        self.assertEqual(len(pubs), 2)
        self.assertIn("VPS voltou", pubs[1])
        self.assertIn("X-Sequence-ID: vps-up-", pubs[1])

    def test_envio_que_falha_e_refeito(self) -> None:
        env = {"DOMAIN": "example.test"}
        self.flags["VPN_DOWN"].touch()
        self.flags["PUB_FAIL"].touch()
        self.run_watch(WATCH_VPS, env)
        self.run_watch(WATCH_VPS, env)
        self.flags["PUB_FAIL"].unlink()
        self.run_watch(WATCH_VPS, env)
        self.assertEqual(len(self.pubs()), 2)
        self.assertIn("VPS fora do ar", self.pubs()[1])


if __name__ == "__main__":
    unittest.main()
