"""O backup do núcleo lê exclusões de serviço de um arquivo fora do repo."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
SERVICE = REPO / "services" / "local-server" / "backup"


def test_backup_b2_reads_extra_excludes() -> None:
    text = (SERVICE / "bin" / "backup-b2.sh").read_text(encoding="utf-8")
    assert 'EXTRA_EXCLUDES="${EXTRA_EXCLUDES:-/etc/nas-backup/extra-excludes}"' in text
    assert 'EXCL+=(--exclude "$line")' in text
    assert '[[ -z "$line" || "$line" == \\#* ]] && continue' in text
