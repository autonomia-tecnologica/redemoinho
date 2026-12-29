"""O estado da casa que a aba Início mostra: problema primeiro, e silêncio do coletor é problema."""

import collections
import json

import house_status
from http_api import house_items

NOW = 1_800_000_000


def journal(hours_ago):
    return json.dumps({"__REALTIME_TIMESTAMP": str(int((NOW - hours_ago * 3600) * 1e6))})


def test_backup_age_decides_the_state():
    assert house_status.backup(NOW, journal(3)) == {"name": "backup: completo há 3 h", "state": "up"}
    assert house_status.backup(NOW, journal(24 * 22)) == {"name": "backup: completo há 22 dias", "state": "down"}
    assert house_status.backup(NOW, None)["state"] == "down"
    assert house_status.backup(NOW, "")["state"] == "down"


def test_containers_are_summarised_and_only_problems_are_named():
    listing = ("a\trunning\tUp 3 days (healthy)\nb\trunning\tUp 1 hour (unhealthy)\n"
               "m-radarr-state-1\trunning\tUp (unhealthy)\tradarr-state\n"
               "c\texited\tExited (1) 2 days ago\nd\texited\tExited (0) 2 days ago\n")
    assert house_status.containers(listing) == [
        {"name": "b", "state": "down"},
        {"name": "verificação de usuários do radarr", "state": "down"},
        {"name": "c", "state": "down"},
        {"name": "containers: 1 de 4 no ar", "state": "down"},
    ]
    assert house_status.containers(None)[0]["state"] == "down"


def test_full_disk_is_a_problem():
    usage = collections.namedtuple("usage", "total used free")
    mounts = "/dev/sda1 / ext4 rw 0 0\n/dev/sdb1 /mnt/Media ext4 rw 0 0\ntmpfs /tmp tmpfs rw 0 0\n"
    sizes = {"/": usage(100, 10, 90), "/mnt/Media": usage(100, 95, 5)}
    assert house_status.disks(mounts, usage=sizes.__getitem__) == [
        {"name": "disco /: 10%", "state": "up"},
        {"name": "disco /mnt/Media: 95%", "state": "down"},
    ]


def test_api_reads_the_file_and_flags_a_stopped_collector(tmp_path):
    path = tmp_path / "house.json"
    assert house_items(path, NOW) == []
    path.write_text(json.dumps({"at": NOW - 60, "items": [{"name": "x", "state": "up"}, {"name": 1}]}))
    assert house_items(path, NOW) == [{"name": "x", "state": "up"}]
    path.write_text(json.dumps({"at": NOW - 3600, "items": [{"name": "x", "state": "up"}]}))
    assert house_items(path, NOW) == [{"name": "monitor da casa parado há 60 min", "state": "down"}]
