"""Testes dos deep links `redemoinho://<slug>` dos APKs que ficam no build.

Contrato do : a activity principal de cada app mantém o `MAIN`/`LAUNCHER`, continua
`exported` e ganha um segundo intent-filter `VIEW` + `DEFAULT` + `BROWSABLE` com
`data scheme="redemoinho" host="<pasta>"`. O slug é o nome da pasta do app. `apps` e `alertas`
saíram do build na  (o painel os substitui); a pasta-fonte fica só como referência.

Rodar da raiz da worktree (pasta `redemoinho/`):
    python3 -m unittest discover -s apps/shared/tests -v
"""

from __future__ import annotations

import pathlib
import unittest
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
APPS = HERE.parent.parent
ANDROID = "{http://schemas.android.com/apk/res/android}"

SCHEME = "redemoinho"
SLUGS = ("painel",)
MANIFESTS = {slug: APPS / slug / "android" / "AndroidManifest.xml" for slug in SLUGS}

ACTION_MAIN = "android.intent.action.MAIN"
ACTION_VIEW = "android.intent.action.VIEW"
CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER"
CATEGORY_DEFAULT = "android.intent.category.DEFAULT"
CATEGORY_BROWSABLE = "android.intent.category.BROWSABLE"


def _actions(intent_filter: ET.Element) -> set[str]:
    return {el.get(ANDROID + "name") for el in intent_filter.findall("action")}


def _categories(intent_filter: ET.Element) -> set[str]:
    return {el.get(ANDROID + "name") for el in intent_filter.findall("category")}


def _data(intent_filter: ET.Element) -> list[tuple[str | None, str | None]]:
    return [
        (el.get(ANDROID + "scheme"), el.get(ANDROID + "host"))
        for el in intent_filter.findall("data")
    ]


class IntentsTests(unittest.TestCase):
    def _optional(self, slug: str) -> ET.Element:
        return ET.parse(MANIFESTS[slug]).getroot()

    def _main_activity(self, slug: str) -> ET.Element:
        """A activity com o `MAIN`/`LAUNCHER` (a mesma que recebe o deep link)."""
        root = self._optional(slug)
        found = [
            activity
            for activity in root.iter("activity")
            for intent_filter in activity.findall("intent-filter")
            if ACTION_MAIN in _actions(intent_filter)
            and CATEGORY_LAUNCHER in _categories(intent_filter)
        ]
        self.assertEqual(
            len(found), 1, f"{slug}: esperada uma activity MAIN/LAUNCHER, achei {len(found)}"
        )
        return found[0]

    def _deep_link_filters(self, slug: str) -> list[ET.Element]:
        root = self._optional(slug)
        return [
            intent_filter
            for activity in root.iter("activity")
            for intent_filter in activity.findall("intent-filter")
            if any(scheme == SCHEME for scheme, _ in _data(intent_filter))
        ]

    def test_manifests_exist(self):
        for slug, path in MANIFESTS.items():
            with self.subTest(app=slug):
                self.assertTrue(path.is_file(), f"falta {path}")

    def test_main_launcher_stays(self):
        # O atalho da tela inicial continua: o deep link é um segundo filtro.
        for slug in SLUGS:
            with self.subTest(app=slug):
                activity = self._main_activity(slug)
                launcher = [
                    intent_filter
                    for intent_filter in activity.findall("intent-filter")
                    if ACTION_MAIN in _actions(intent_filter)
                ]
                self.assertTrue(launcher, f"{slug}: a activity principal perdeu o MAIN")
                self.assertIn(CATEGORY_LAUNCHER, _categories(launcher[0]))

    def test_main_activity_is_exported(self):
        for slug in SLUGS:
            with self.subTest(app=slug):
                activity = self._main_activity(slug)
                self.assertEqual(
                    activity.get(ANDROID + "exported"),
                    "true",
                    f"{slug}: a activity principal tem de ser exported",
                )

    def test_deep_link_filter_on_the_main_activity(self):
        for slug in SLUGS:
            with self.subTest(app=slug):
                activity = self._main_activity(slug)
                matching = []
                for intent_filter in activity.findall("intent-filter"):
                    actions = _actions(intent_filter)
                    categories = _categories(intent_filter)
                    data = _data(intent_filter)
                    if (
                        ACTION_VIEW in actions
                        and CATEGORY_DEFAULT in categories
                        and CATEGORY_BROWSABLE in categories
                        and (SCHEME, slug) in data
                    ):
                        matching.append(intent_filter)
                self.assertTrue(
                    matching,
                    f"{slug}: falta o intent-filter VIEW+DEFAULT+BROWSABLE com "
                    f'scheme="{SCHEME}" host="{slug}" na activity principal',
                )
                self.assertEqual(len(matching), 1, f"{slug}: deep link duplicado")

    def test_hosts_are_the_folders_and_distinct(self):
        # Um slug por pasta: o host é o nome da pasta, e nenhum app repete o do outro.
        hosts: dict[str, str] = {}
        for slug in SLUGS:
            with self.subTest(app=slug):
                filters = self._deep_link_filters(slug)
                self.assertEqual(len(filters), 1, f"{slug}: esperado um deep link, achei {len(filters)}")
                host = _data(filters[0])[0][1]
                self.assertEqual(host, slug, f"{slug}: host {host!r} difere da pasta")
                hosts[slug] = host
        self.assertEqual(len(set(hosts.values())), len(SLUGS), f"hosts repetidos: {hosts}")


if __name__ == "__main__":
    unittest.main()
