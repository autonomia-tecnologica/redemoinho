"""Relatorio do deploy: itens e contagens, sem CLI."""

from __future__ import annotations

from dataclasses import dataclass

OK = "ok"
DRIFT = "drift"
ERROR = "error"
ACTION = "action"


@dataclass(frozen=True)
class Item:
    section: str
    label: str
    status: str
    detail: str = ""


@dataclass
class Report:
    mode: str
    items: list[Item]
    offline: bool = False

    def add(self, section: str, label: str, status: str, detail: str = "") -> None:
        self.items.append(Item(section, label, status, detail))

    def counts(self) -> dict[str, int]:
        return {
            status: sum(1 for item in self.items if item.status == status)
            for status in (OK, DRIFT, ERROR, ACTION)
        }

    def ok(self) -> bool:
        return all(item.status in (OK, ACTION) for item in self.items)

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "offline": self.offline,
            "ok": self.ok(),
            "counts": self.counts(),
            "items": [
                {
                    "section": i.section,
                    "label": i.label,
                    "status": i.status,
                    "detail": i.detail,
                }
                for i in self.items
            ],
        }
