"""Vigias do NAS e da VPS: watch-nas.sh (VPS) e watch-vps.sh (NAS), com stubs.

Os stubs são arquivos de controle numa pasta temporária: o headscale (JSON de nós com `lastSeen`),
o tailscale (ping ok ou não), o curl (health da VPS e envio ao ntfy). O envio ao ntfy é registrado num
log; o tópico tem de ir pelo stdin do curl, nunca em argv. Cobre: blink curto não avisa, 15 min sem
heartbeat avisa uma vez, a volta avisa uma vez, ping/nó offline não são aviso separado quando o
heartbeat está fresco, fallback nó+ping com o mesmo limiar, Headscale fora não inventa queda, envio
que falha é refeito e --dry-run não publica nem grava estado.

Rodar: pytest tests/tools/desktop/redemoinho-cli/deploy/vps  (ou: python3 -m unittest discover -s tests/tools/desktop/redemoinho-cli/deploy/vps -p 'test_watch*.py')
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[6]
REPO = ROOT

WATCH_NAS = REPO / "ansible" / "files" / "border-server" / "host" / "bin" / "watch-nas.sh"
WATCH_VPS = REPO / "ansible" / "files" / "local-server" / "bin" / "watch-vps.sh"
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

# O JSON imita o `headscale nodes list -o json` (0.29): `online` e `lastSeen` em RFC3339. O lastSeen é
# relativo ao NOW de cada rodada, para o teste controlar a idade do heartbeat sem reescrever arquivo.
HS_STUB = """#!/usr/bin/env bash
mode="${HS_MODE:-hb}"
now="${NOW:?}"
iso() { date -u -d "@$(( now - $1 ))" +%Y-%m-%dT%H:%M:%S.000000Z; }
on=true; [[ "${NODE_ONLINE:-true}" == true ]] || on=false
case "$mode" in
  fail) exit 1 ;;
  absent)
    printf '[{"name":"vps","online":true,"tags":["tag:proxy"],"lastSeen":"%s"}]\\n' "$(iso 30)"
    ;;
  nols)
    printf '[{"name":"nas","online":%s,"tags":["tag:homenas"]}]\\n' "$on"
    ;;
  zero)
    printf '[{"name":"nas","online":%s,"tags":["tag:homenas"],"lastSeen":"0001-01-01T00:00:00Z"}]\\n' "$on"
    ;;
  *)
    printf '[{"name":"nas","online":%s,"tags":["tag:homenas"],"lastSeen":"%s"},{"name":"vps","online":true,"tags":["tag:proxy"],"lastSeen":"%s"}]\\n' \\
      "$on" "$(iso "${HB_OFFSET:-60}")" "$(iso 30)"
    ;;
esac
"""

TS_STUB = """#!/usr/bin/env bash
# Stub do `tailscale ping`: ok se TS_UP existir.
[[ -e "$TS_UP" ]] && exit 0
exit 1
"""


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
        self.now = 1_760_000_000
        self.flags = {n: self.tmp / n for n in ("PUB_FAIL", "VPN_DOWN", "AUTH_DOWN", "TS_UP")}
        self.flags["TS_UP"].touch()
        self.extra: dict[str, str] = {}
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
            "TS_UP": str(self.flags["TS_UP"]),
            "PUB_FAIL": str(self.flags["PUB_FAIL"]),
            "VPN_DOWN": str(self.flags["VPN_DOWN"]),
            "AUTH_DOWN": str(self.flags["AUTH_DOWN"]),
            "STATE_DIR": str(self.state),
            "LOCAL_SERVER_IP": "192.0.2.5",
            "TOPIC_FILE": str(self.topic),
            "NTFY_URL": "https://ntfy.test",
            "SIGNAL_MAX": "900",
            "NOW": str(self.now),
            "HS_MODE": "hb",
            "HB_OFFSET": "60",
            "NODE_ONLINE": "true",
        }
        env.update(self.extra)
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

    def assert_topic_not_in_args(self) -> None:
        for ln in self.pubs():
            self.assertNotIn(TOPIC, ln, "o tópico não pode ir em argv")
        self.assertTrue(self.log.with_name(self.log.name + ".stdin").exists())
        self.assertIn(TOPIC, self.log.with_name(self.log.name + ".stdin").read_text(encoding="utf-8"))


class WatchNasTest(WatchTest):
    def test_blink_curto_nao_avisa(self) -> None:
        # 14 min sem heartbeat e a volta: nada (queda de energia curta não vira spam).
        self.assertEqual(self.run_watch(WATCH_NAS, {"HB_OFFSET": "840"}).returncode, 0)
        self.assertEqual(self.run_watch(WATCH_NAS, {"HB_OFFSET": "60"}).returncode, 0)
        self.assertEqual(self.pubs(), [])

    def test_15_min_sem_heartbeat_avisa_uma_vez(self) -> None:
        r = self.run_watch(WATCH_NAS, {"HB_OFFSET": "900"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.pubs(), [])
        r = self.run_watch(WATCH_NAS, {"HB_OFFSET": "960"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "1020"})
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "1080"})
        pubs = self.pubs()
        self.assertEqual(len(pubs), 1)
        self.assertIn("NAS fora do ar", pubs[0])
        self.assertIn("X-Sequence-ID: nas-down-", pubs[0])
        self.assertIn("Priority: high", pubs[0])
        self.assert_topic_not_in_args()

    def test_volta_avisa_uma_vez(self) -> None:
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "960"})
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "60"})
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "60"})
        pubs = self.pubs()
        self.assertEqual(len(pubs), 2)
        self.assertIn("NAS fora do ar", pubs[0])
        self.assertIn("NAS voltou", pubs[1])
        self.assertIn("X-Sequence-ID: nas-up-", pubs[1])
        self.assertIn("Priority: default", pubs[1])

    def test_ping_sem_resposta_nao_e_aviso_separado(self) -> None:
        # Heartbeat fresco, mas o nó aparece offline e o ping não responde: é diagnóstico, não um aviso.
        self.flags["TS_UP"].unlink()
        env = {"HB_OFFSET": "60", "NODE_ONLINE": "false"}
        self.run_watch(WATCH_NAS, env)
        self.run_watch(WATCH_NAS, env)
        self.run_watch(WATCH_NAS, env)
        self.assertEqual(self.pubs(), [])

    def test_sem_lastseen_usa_no_ping_com_15_min(self) -> None:
        # Headscale sem lastSeen: fallback nó+ping, mas ainda com 15 min de falha seguida.
        self.flags["TS_UP"].unlink()
        env = {"HS_MODE": "nols", "NODE_ONLINE": "false"}
        for _ in range(8):  # 14 min de falha
            self.run_watch(WATCH_NAS, env)
        self.assertEqual(self.pubs(), [])
        self.run_watch(WATCH_NAS, env)  # 16 min
        pubs = self.pubs()
        self.assertEqual(len(pubs), 1)
        self.assertIn("NAS fora do ar", pubs[0])
        self.run_watch(WATCH_NAS, env)
        self.assertEqual(len(self.pubs()), 1)

    def test_lastseen_zero_nao_vira_queda_falsa(self) -> None:
        # Headscale reiniciado (lastSeen zerado) e nó online: fallback, sem alerta falso.
        env = {"HS_MODE": "zero"}
        self.run_watch(WATCH_NAS, env)
        self.run_watch(WATCH_NAS, env)
        self.assertEqual(self.pubs(), [])

    def test_headscale_fora_nao_inventa_queda(self) -> None:
        # Sem leitura do Headscale o vigia não sabe do NAS: não publica nem grava queda.
        env = {"HS_MODE": "fail"}
        for _ in range(10):
            r = self.run_watch(WATCH_NAS, env)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.pubs(), [])

    def test_no_ausente_no_headscale_cai_no_fallback(self) -> None:
        env = {"HS_MODE": "absent"}
        for _ in range(8):
            self.run_watch(WATCH_NAS, env)
        self.assertEqual(self.pubs(), [])
        self.run_watch(WATCH_NAS, env)
        self.assertEqual(len(self.pubs()), 1)
        self.assertIn("NAS fora do ar", self.pubs()[0])

    def test_envio_que_falha_e_refeito_na_proxima_rodada(self) -> None:
        self.flags["PUB_FAIL"].touch()
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "960"})  # tenta e falha: fica pendente
        self.assertEqual(len(self.pubs()), 1)
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "1020"})  # sem nova troca: reenvia
        self.assertEqual(len(self.pubs()), 2)
        self.flags["PUB_FAIL"].unlink()
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "1080"})  # reenvia com sucesso
        self.assertEqual(len(self.pubs()), 3)
        self.assertIn("NAS fora do ar", self.pubs()[2])
        self.run_watch(WATCH_NAS, {"HB_OFFSET": "1140"})  # já enviado: não reenvia
        self.assertEqual(len(self.pubs()), 3)

    def test_dry_run_nao_publica_nem_grava_estado(self) -> None:
        self.state.mkdir()
        (self.state / "state").write_text(
            "estado=ok\nfail_since=0\nqueda=0\npend=\npend_seq=\n", encoding="utf-8")
        before = (self.state / "state").read_text(encoding="utf-8")
        r = self.run_watch(WATCH_NAS, {"HB_OFFSET": "960"}, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("publicaria \"NAS fora do ar", r.stdout)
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
