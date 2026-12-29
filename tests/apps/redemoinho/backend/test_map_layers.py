"""O mapa em camadas: agrupa o que o coletor viu e nunca pinta de verde o que não tem leitura."""

from map_layers import build

NOW = 1_800_000_000
HOUSE = {"at": NOW - 60, "items": [{"name": "backup: completo há 1 h", "state": "up"}], "containers": [
    {"name": "radarr", "project": "media", "state": "up"},
    {"name": "verificação de usuários do radarr", "project": "media", "state": "down"},
    {"name": "authelia", "project": "authelia", "state": "up"}]}


def rows(document):
    return {r["name"]: r for layer in document["layers"] for r in layer["rows"]}


def test_groups_and_states():
    found = rows(build(HOUSE, [{"name": "vps", "state": "up"}],
                       {"caminhos": [{"de": "desktop", "para": "nas", "como": "login"}]}, NOW))
    assert (found["Mídia"]["state"], found["Mídia"]["detail"]) == ("warn", "1 de 2 com problema")
    assert found["Mídia"]["children"][0]["name"] == "verificação de usuários do radarr"
    assert found["Identidade e senhas"]["state"] == "up"
    assert found["VPS (borda)"]["state"] == "up"
    assert found["Desktop (autoridade)"]["state"] == "unknown"
    assert found["NAS"]["reach"] == ["desktop: login"]


def test_stale_reading_is_unknown():
    found = rows(build(dict(HOUSE, at=NOW - 3600), [], {}, NOW))
    assert found["NAS"]["state"] == "unknown" and found["HD do NAS e Backblaze"]["state"] == "unknown"
    assert "Mídia" not in found
