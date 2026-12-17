"""Local HTTP server that owns the teach-helper state and the board API."""

from __future__ import annotations

import json
import os
import signal
import shutil
import subprocess
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path

from teach import config
from teach.chromium import chromium_pids, chromium_running, close_chromium
from teach import install
from teach import layout as obs_layout
from teach import lesson
from teach import media as media_pool
from teach.director import Director
from teach.notifications import Notifications
from teach.web import Handler
from teach.obs_client import Obs, ObsError, port_open, wait_port



class Shared:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.mode = "draw"
        self.media = ""  # what the board paints (applied under the curtain)
        self.media_wanted = ""  # what the person last chose (the target)
        self.version = 0
        self.obs: Obs | None = None
        self.obs_proc: subprocess.Popen | None = None
        self.obs_owned = False
        self.board_proc: subprocess.Popen | None = None
        self.notifications = Notifications()
        self.started = False
        self.board_hidden = False  # the board is away from its monitor (desktop, Ctrl+5)
        self.lesson = ""  # slug of the lesson being recorded
        self.port = 0
        self.media_index = 0
        self.transition = 0
        self.director = Director(self, cond=self.cond)
        self._load_media_state()

    # ---- ports of the director (see director.py) -------------------

    def apply_target(self, kind: str, media: str, clear_ink: bool) -> int | None:
        """Under the closed curtain: set what the board paints. Cheap, no I/O."""
        with self.lock:
            changed = False
            mode = "media" if kind == "media" else "draw"
            if mode != self.mode:
                self.mode = mode
                changed = True
            if kind == "media" and media != self.media:
                self.media = media
                changed = True
            if clear_ink:
                self.transition += 1
                changed = True
            if not changed:
                return None
            self.version += 1
            self.cond.notify_all()
            return self.version

    def ensure_program(self) -> None:
        if self.ensure_obs().ensure_program(obs_layout.PROGRAM):
            print("[teach-helper] OBS was not on the Program scene; put it back", flush=True)

    def set_camera(self, layout: str) -> None:
        """Only the camera and ink layers change (full, corner, off or desktop); the "Lousa", which is
        the screen capture, is never hidden."""
        self.ensure_obs().set_camera_layout(layout)

    # ---- vignette (Ctrl+4) -------------------------------------------

    def vignette_seconds(self) -> float:
        value = self.cfg.get("vignette", {}).get("seconds", 4.0)
        try:
            return max(0.5, float(value))
        except (TypeError, ValueError):
            return 4.0

    def show_vignette(self) -> dict:
        self.director.request("vignette")
        return self.state()

    # ---- media slideshow ---------------------------------------------

    def _media_state_path(self) -> Path:
        return config.CACHE / "media.json"

    def _load_media_state(self) -> None:
        try:
            data = json.loads(self._media_state_path().read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return
        name = str(data.get("name", ""))
        items = self.pool_items()
        for index, item in enumerate(items):
            if item["name"] == name:
                self.media = name
                self.media_wanted = name
                self.media_index = index
                return

    def _persist_media(self) -> None:
        config.CACHE.mkdir(parents=True, exist_ok=True)
        self._media_state_path().write_text(
            json.dumps({"name": self.media}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _current_media_index(self) -> int:
        items = self.pool_items()
        for index, item in enumerate(items):
            if item["name"] == self.media:
                return index
        return 0

    # ---- board state -------------------------------------------------

    def state(self) -> dict:
        with self.lock:
            items = self.pool_items()
            program, curtain = self.director.snapshot()
            program["media"] = self.media if program["kind"] == "media" else ""
            return {
                "lesson": self.lesson,
                "mode": self.mode,
                "media": self.media,
                "media_url": self.media_url(self.media) if self.media else "",
                "media_index": self._current_media_index(),
                "media_total": len(items),
                "version": self.version,
                "transition": self.transition,
                "drawing": program["kind"] == "draw",
                "pool": str(config.pool_dir(self.cfg)),
                "program": program,
                "curtain": curtain,
            }

    def wait_state(self, since: int | None, seq: int | None, timeout: float = 20.0) -> dict:
        """Long poll: returns when the board version or the curtain command changed."""

        def changed() -> bool:
            _, curtain = self.director.snapshot()
            return (since is not None and self.version != since) or (
                seq is not None and curtain["seq"] != seq
            )

        with self.cond:
            if since is not None or seq is not None:
                self.cond.wait_for(changed, timeout)
            return self.state()

    def ack(self, data: dict) -> dict:
        client = data.get("client")
        if client == "board":
            self.director.ack_board(int(data["version"]))
        elif client == "debug":
            print(f"[teach-helper] curtain page: {str(data.get('msg', ''))[:300]}", flush=True)
        elif client == "curtain":
            state = str(data.get("state", ""))
            if state not in {"closed", "open"}:
                raise ValueError(f"estado de ack inválido: {state}")
            self.director.ack_curtain(int(data["seq"]), state)
        else:
            raise ValueError(f"cliente de ack inválido: {client}")
        return {"ok": True}

    def notify(self) -> None:
        with self.cond:
            self.cond.notify_all()

    def lesson_data(self) -> dict | None:
        if self.lesson:
            return lesson.for_slug(self.lesson, self.cfg)
        return lesson.latest()

    def lesson_folder(self) -> Path | None:
        if self.lesson:
            folder = lesson.folder_for(self.lesson, self.cfg)
            return folder if folder.is_dir() else None
        path = lesson.lesson_path()
        return path.parent if path else None

    def media_url(self, name: str) -> str:
        return media_pool.url_for(name, self.lesson_data())

    def pool_items(self) -> list[dict]:
        exts = {e.lower() for e in self.cfg.get("media_extensions", [])}
        return media_pool.slides(config.pool_dir(self.cfg), exts, self.lesson_data())

    def select_media(self, name: str) -> dict:
        if name.startswith("anim:"):
            if not media_pool.is_animation(name, self.lesson_data()):
                raise ValueError(f"animação desconhecida: {name}")
        else:
            base = config.pool_dir(self.cfg)
            target = (base / name).resolve()
            try:
                target.relative_to(base.resolve())
            except ValueError as exc:
                raise ValueError("mídia fora do pool") from exc
            if not target.is_file():
                raise ValueError(f"mídia não encontrada: {name}")
            if target.suffix.lower() not in {e.lower() for e in self.cfg["media_extensions"]}:
                raise ValueError(f"extensão não suportada: {target.suffix}")
        for index, item in enumerate(self.pool_items()):
            if item["name"] == name:
                self.media_index = index
                break
        self.media_wanted = name
        self._persist_media()
        self.director.request("media", media=name)
        return self.state()

    def step_media(self, delta: int) -> dict:
        items = self.pool_items()
        if not items:
            raise ValueError(f"pool vazio: coloque arquivos em {config.pool_dir(self.cfg)}")
        current = 0
        for index, item in enumerate(items):
            if item["name"] == self.media_wanted:
                current = index
                break
        target = (current + int(delta)) % len(items)
        return self.select_media(items[target]["name"])

    def board_mode(self, mode: str) -> dict:
        if mode not in {"draw", "media"}:
            raise ValueError(f"modo inválido: {mode}")
        if mode == "media" and self.media_wanted:
            self.director.request("media", media=self.media_wanted)
        else:
            self.director.request("draw")
        return self.state()

    # ---- OBS and windows ---------------------------------------------

    PORTAL = "xdg-desktop-portal-wlr.service"  # hands the screen to OBS

    def ensure_screen_portal(self) -> None:
        """A dead portal leaves OBS without screen capture, and the take comes out black."""
        systemctl = shutil.which("systemctl")
        if not systemctl:
            return
        if subprocess.run([systemctl, "--user", "is-active", "--quiet", self.PORTAL], check=False).returncode == 0:
            return
        done = subprocess.run(
            [systemctl, "--user", "restart", self.PORTAL, "xdg-desktop-portal.service"], check=False
        )
        if done.returncode != 0:
            raise ObsError(f"o serviço que captura a tela não subiu ({self.PORTAL}); a gravação sairia preta")
        time.sleep(1.0)

    def ensure_obs(self, configure: bool = False) -> Obs:
        if self.obs is None:
            self.obs = Obs(self.cfg["obs"])
        if not port_open(self.cfg["obs"]["host"], int(self.cfg["obs"]["port"])):
            obs_bin = shutil.which("obs")
            if not obs_bin:
                raise ObsError("OBS não encontrado no PATH")
            self.ensure_screen_portal()
            self.obs.close()
            try:
                # regenerated at every start we own: `redemoinho teach start` is all the person runs
                for path in install.install_collection():
                    print(f"[teach-helper] OBS: instalado {path}", flush=True)
            except Exception as exc:
                print(f"[teach-helper] OBS: coleção não instalada: {exc}", flush=True)
            log = config.CACHE / "obs.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("ab") as out:
                self.obs_proc = subprocess.Popen(
                    [
                        obs_bin,
                        "--collection",
                        self.cfg["obs"]["collection"],
                        "--profile",
                        self.cfg["obs"]["profile"],
                        "--scene",
                        obs_layout.PROGRAM,
                    ],
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            self.obs_owned = True
            wait_port(self.cfg["obs"]["host"], int(self.cfg["obs"]["port"]))
            time.sleep(0.8)
        elif configure:
            # Only once at start; doing this on every shortcut added a second
            # and a half of delay to Ctrl+1 and Ctrl+2.
            try:
                self.obs.set_collection(self.cfg["obs"]["collection"])
                self.obs.set_profile(self.cfg["obs"]["profile"])
            except ObsError as exc:
                print(f"[teach-helper] coleção/perfil do OBS: {exc}", flush=True)
        return self.obs

    def start_board(self) -> None:
        profile = config.expand(self.cfg["board"]["user_data_dir"])
        if self.board_proc is not None and self.board_proc.poll() is None:
            return
        close_chromium(profile)  # a leftover board points to an old server
        profile.mkdir(parents=True, exist_ok=True)
        log = config.CACHE / "board.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        url = f"http://127.0.0.1:{self.port}/"
        binary = shutil.which(self.cfg["board"].get("chromium", "chromium"))
        if not binary:
            raise RuntimeError("Chromium não encontrado no PATH")
        with log.open("ab") as out:
            self.board_proc = subprocess.Popen(
                [
                    binary,
                    f"--app={url}",
                    "--kiosk",
                    f"--user-data-dir={profile}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--password-store=basic",
                    "--ozone-platform-hint=auto",
                    "--autoplay-policy=no-user-gesture-required",
                    "--hide-scrollbars",
                    "--disable-session-crashed-bubble",
                ],
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    def sway(self, command: str) -> None:
        if shutil.which("swaymsg"):
            subprocess.run(
                ["swaymsg", command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def focus_board(self) -> None:
        title = self.cfg["board"]["title"]
        if self.board_hidden:
            # back to its monitor before `focus`, which would otherwise switch to BOARD_AWAY
            work = self.cfg["window"]["work_output"]
            self.sway(f'[title="{title}"] move container to output {work}')
            self.board_hidden = False
        self.sway(f'[title="{title}"] fullscreen enable')
        self.sway(f'[title="{title}"] focus')

    BOARD_AWAY = "teach-board"  # workspace nobody looks at, where the board waits during the desktop

    def show_desktop(self) -> None:
        """Desktop (Ctrl+5): the capture is the board's monitor, so the kiosk board has to leave it.
        What is then on that monitor's visible workspace is what gets recorded."""
        title = self.cfg["board"]["title"]
        self.sway(f'[title="{title}"] fullscreen disable')
        self.sway(f'[title="{title}"] move container to workspace {self.BOARD_AWAY}')
        self.sway(f'focus output {self.cfg["window"]["work_output"]}')
        self.board_hidden = True

    ARTICLE_TITLE = "artigo"  # the title ends with this (see script.render_article_html)

    def start_article(self) -> bool:
        """Opens the lesson's article in its own window; False when there is none to show."""
        if not self.cfg.get("window", {}).get("article", True) or not self.lesson:
            return False
        source = config.scripts_dir(self.cfg) / self.lesson / "texto.md"
        try:
            lesson = json.loads((source.parent / "lesson.json").read_text(encoding="utf-8"))
            source = source.parent / str(lesson.get("article") or "texto.md")
        except (OSError, json.JSONDecodeError):
            lesson = None
        if not source.is_file():
            return False
        from teach import script

        page = config.CACHE / "article.html"
        try:
            config.CACHE.mkdir(parents=True, exist_ok=True)
            page.write_text(
                script.render_article_html(source.read_text(encoding="utf-8"), lesson),
                encoding="utf-8",
            )
        except (OSError, RuntimeError) as exc:
            print(f"[teach-helper] article: {exc}", flush=True)
            return False
        profile = config.CACHE / "chromium-article"
        if chromium_running(profile):
            return True
        binary = shutil.which(self.cfg["board"].get("chromium", "chromium"))
        if not binary:
            return False
        profile.mkdir(parents=True, exist_ok=True)
        with (config.CACHE / "article.log").open("ab") as out:
            subprocess.Popen(
                [
                    binary,
                    f"--app={page.as_uri()}",
                    f"--user-data-dir={profile}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--password-store=basic",
                    "--ozone-platform-hint=auto",
                ],
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        return True

    def place_windows(self, article: bool = False) -> None:
        """Board alone on the work monitor; OBS on the result monitor, with the article beside
        it (OBS on the left, the article on the right) when there is one."""
        if not shutil.which("swaymsg"):
            return
        work = self.cfg["window"]["work_output"]
        result = self.cfg["window"]["result_output"]
        time.sleep(1.0)
        obs = '[app_id="com.obsproject.Studio"]'
        self.sway(f"{obs} move container to output {result}")
        if article:
            self.sway(f"{obs} fullscreen disable")
            time.sleep(0.5)  # the article window needs a moment to exist
            window = f'[title=".*{self.ARTICLE_TITLE}$"]'
            self.sway(f"{window} move container to output {result}")
            self.sway(f"{window} fullscreen disable")
        else:
            self.sway(f"{obs} fullscreen enable")
        self.sway(f'[title="{self.cfg["board"]["title"]}"] move container to output {work}')
        self.sway(f'[title="{self.cfg["board"]["title"]}"] fullscreen enable')

    def apply_record_dir(self) -> None:
        folder = config.record_dir(self.lesson, self.cfg)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            self.ensure_obs().set_record_dir(str(folder))
        except ObsError as exc:
            print(f"[teach-helper] pasta de gravação no OBS: {exc}", flush=True)

    def start_runtime(self, lesson: str | None = None) -> dict:
        with self.lock:
            if lesson is not None or not self.lesson:
                slug = config.resolve_lesson(lesson, self.cfg)
                config.set_active_lesson(slug)
                self.lesson = slug
            if self.started:
                self.start_board()  # reopens a board that was closed by hand
                self.apply_record_dir()
                return self.state()
            config.ensure_dirs(self.cfg)
            self.notifications.mute()
            self.ensure_obs(configure=True)
            try:
                self.obs.scene(obs_layout.PROGRAM)
                self.obs.fit_camera()
                self.obs.set_input_settings(
                    obs_layout.CURTAIN,
                    {"url": f"http://127.0.0.1:{self.port}/curtain"},
                )
                self.obs.set_camera_layout("full")
                self.obs.set_record_dir(str(self._record_folder()))
                # applied live, so an already installed collection gets them without a reinstall
                self.obs.set_input_settings(obs_layout.SCREEN,
                                            {"ShowCursor": obs_layout.POINTER[obs_layout.SCREEN]})
                self.obs.set_input_volume(obs_layout.MIC_SOURCE, obs_layout.MIC_VOLUME)
            except ObsError as exc:
                print(f"[teach-helper] program scene in OBS: {exc}", flush=True)
            self.start_board()
            self.place_windows(article=self.start_article())
            self.mode = "draw"
            self.transition += 1
            self.version += 1
            self.director.reset("camera")
            self.board_hidden = False  # place_windows just put it on its monitor
            self.director.start()
            self.started = True
            return self.state()

    def finish_recording(self, timeout: float = 20.0) -> None:
        """OBS closed while recording hangs and ends up killed: stop the take and wait for it."""
        try:
            if not self.obs.record("status").get("outputActive"):
                return
            self.obs.record("stop")
            deadline = time.monotonic() + timeout
            while self.obs.record("status").get("outputActive") and time.monotonic() < deadline:
                time.sleep(0.2)
        except ObsError as exc:
            print(f"[teach-helper] gravação ao fechar: {exc}", flush=True)

    def stop_runtime(self) -> None:
        with self.lock:
            if self.obs is not None:
                self.finish_recording()
                self.obs.close()
            if self.board_proc is not None:
                self.board_proc.terminate()
                try:
                    self.board_proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.board_proc.kill()
                self.board_proc = None
            close_chromium(config.expand(self.cfg["board"]["user_data_dir"]))
            close_chromium(config.CACHE / "chromium-article")
            if self.obs_owned and self.obs_proc is not None:
                self.obs_proc.terminate()
                try:
                    self.obs_proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    self.obs_proc.kill()
                self.obs_proc = None
            self.notifications.restore()
            self.started = False

    def switch_scene(self, number: str) -> dict:
        """A key only sets the target; the director does the rest under the curtain.

        1 camera full, 2 drawing with the camera in the corner, 3 media engine (no camera),
        4 vignette (alone, then back to the camera), 5 desktop, 6 pause.
        """
        key = str(number)
        if key not in self.cfg["scenes"]:
            raise ValueError(f"cena inválida: {number}; use 1..6")
        if key == "4":
            return self.show_vignette()
        if key == "3":
            items = self.pool_items()
            if items:
                if all(item["name"] != self.media_wanted for item in items):
                    self.media_wanted = items[0]["name"]
                    self.media_index = 0
                    self._persist_media()
                self.director.request("media", media=self.media_wanted)
            else:
                self.director.request("draw")
            return self.state()
        self.director.request({"1": "camera", "2": "draw", "5": "desktop", "6": "pause"}[key])
        return self.state()

    def _record_folder(self) -> Path:
        folder = config.record_dir(config.resolve_lesson(self.lesson, self.cfg), self.cfg)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def record(self, action: str) -> dict:
        obs = self.ensure_obs()
        if action in ("start", "toggle"):
            # a new take always lands in the folder of the lesson, whatever the profile says
            if not obs.record("status").get("outputActive"):
                obs.set_record_dir(str(self._record_folder()))
        data = obs.record(action)
        if action == "status":
            return {
                "active": bool(data.get("outputActive")),
                "paused": bool(data.get("outputPaused")),
            }
        return {"ok": True, "action": action}


def _watch_board(shared: "Shared") -> None:
    """Closing the board window ends the session: closes the OBS we started and exits.

    OBS is only an add-on of the board, so the person never needs a separate `stop`.
    """
    profile = config.expand(shared.cfg["board"]["user_data_dir"])
    seen = False
    while True:
        time.sleep(1.0)
        if not shared.started:
            seen = False
            continue
        if chromium_running(profile):
            seen = True
            continue
        if seen:
            print("[teach-helper] lousa fechada; encerrando OBS e servidor", flush=True)
            try:
                shared.stop_runtime()
            finally:
                config.clear_state()
                os.kill(os.getpid(), signal.SIGTERM)
            return


def serve() -> None:
    cfg = config.load()
    config.ensure_dirs(cfg)
    shared = Shared(cfg)
    Handler.shared = shared
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    shared.port = httpd.server_address[1]
    config.write_state(
        {"pid": os.getpid(), "port": shared.port, "started": time.time()}
    )
    threading.Thread(target=_watch_board, args=(shared,), daemon=True).start()
    shared.director.start()
    try:
        httpd.serve_forever()
    finally:
        config.clear_state()
        httpd.server_close()
