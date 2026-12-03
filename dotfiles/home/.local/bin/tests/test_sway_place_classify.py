"""sway-place: classificar a janela (firefox, viewer de VM, thunderbird) e decidir se move."""

from __future__ import annotations

import unittest

from sway_place_helpers import mod, window


class IsFirefoxTests(unittest.TestCase):
    def test_app_id_firefox(self):
        self.assertTrue(mod.is_firefox({"app_id": "firefox"}))

    def test_class_firefox(self):
        for cls in ("Firefox", "firefox"):
            with self.subTest(cls=cls):
                self.assertTrue(mod.is_firefox({"window_properties": {"class": cls}}))

    def test_app_comum_nao_e_firefox(self):
        self.assertFalse(mod.is_firefox({"app_id": "ghostty"}))


class IsVmViewerTests(unittest.TestCase):
    def test_app_id_remote_viewer(self):
        self.assertTrue(mod.is_vm_viewer({"app_id": "remote-viewer"}))

    def test_app_id_virt_viewer(self):
        self.assertTrue(mod.is_vm_viewer({"app_id": "virt-viewer"}))

    def test_class_com_maiusculas(self):
        for cls in ("Remote-viewer", "VIRT-VIEWER", "Remote-Viewer"):
            with self.subTest(cls=cls):
                self.assertTrue(mod.is_vm_viewer({"window_properties": {"class": cls}}))

    def test_app_id_com_maiusculas(self):
        self.assertTrue(mod.is_vm_viewer({"app_id": "Remote-Viewer"}))

    def test_nomes_parecidos_nao_sao_viewer(self):
        for nome in ("viewer", "remoteviewer", "virt-viewer-helper", "firefox", "ghostty"):
            with self.subTest(nome=nome):
                self.assertFalse(mod.is_vm_viewer({"app_id": nome}))


class IsThunderbirdTests(unittest.TestCase):
    def test_app_id_thunderbird(self):
        self.assertTrue(mod.is_thunderbird({"app_id": "thunderbird"}))

    def test_app_id_com_maiusculas(self):
        for app_id in ("Thunderbird", "THUNDERBIRD"):
            with self.subTest(app_id=app_id):
                self.assertTrue(mod.is_thunderbird({"app_id": app_id}))

    def test_app_id_wayland_org_mozilla(self):
        for app_id in ("org.mozilla.Thunderbird", "ORG.MOZILLA.THUNDERBIRD",
                       "org.mozilla.thunderbird"):
            with self.subTest(app_id=app_id):
                self.assertTrue(mod.is_thunderbird({"app_id": app_id}))

    def test_class_thunderbird(self):
        for cls in ("Thunderbird", "thunderbird", "THUNDERBIRD"):
            with self.subTest(cls=cls):
                self.assertTrue(mod.is_thunderbird({"window_properties": {"class": cls}}))

    def test_class_no_topo_do_container(self):
        self.assertTrue(mod.is_thunderbird({"class": "Thunderbird"}))

    def test_nomes_parecidos_nao_sao_thunderbird(self):
        for nome in ("thunderbird-helper", "thunderbird-bin", "thunder", "firefox", "ghostty"):
            with self.subTest(nome=nome):
                self.assertFalse(mod.is_thunderbird({"app_id": nome}))
                self.assertFalse(
                    mod.is_thunderbird({"window_properties": {"class": nome}})
                )


class ShouldPlaceTests(unittest.TestCase):
    def test_janela_normal(self):
        self.assertTrue(mod.should_place(window()))

    def test_dialog_nao_move(self):
        self.assertFalse(mod.should_place(window(window_type="dialog")))

    def test_flutuante_nao_move(self):
        for floating in ("user_on", "auto_on"):
            with self.subTest(floating=floating):
                self.assertFalse(mod.should_place(window(floating=floating)))

    def test_firefox_sempre_move(self):
        self.assertTrue(mod.should_place(window(app_id="firefox", window_type="dialog")))

    def test_thunderbird_normal_move(self):
        self.assertTrue(mod.should_place(window(app_id="thunderbird")))

    def test_thunderbird_dialog_nao_move(self):
        for extra in ({"window_type": "dialog"}, {"window_type": "popup"},
                      {"floating": "user_on"}, {"floating": "auto_on"}):
            with self.subTest(extra=extra):
                self.assertFalse(mod.should_place(window(app_id="thunderbird", **extra)))

    def test_viewer_sempre_move(self):
        for extra in (
            {"window_type": "dialog"},
            {"window_type": "popup"},
            {"floating": "user_on"},
            {"floating": "auto_on"},
        ):
            for key in ("app_id", "class"):
                con = window(app_id="remote-viewer", **extra) if key == "app_id" else \
                    window(window_properties={"class": "Virt-Viewer"}, **extra)
                with self.subTest(key=key, extra=extra):
                    self.assertTrue(mod.should_place(con))
