"""Tiny OBS WebSocket 5 client used by teach-helper."""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import threading
import time
import uuid
from pathlib import Path

from websockets.sync.client import connect

from teach import config
from teach import layout as obs_layout
from teach.log import log as _log

OBS_WS_CONFIG = Path.home() / ".config" / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json"


class ObsError(RuntimeError):
    pass


def ws_config() -> dict:
    try:
        cfg = json.loads(OBS_WS_CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ObsError(f"config do OBS WebSocket não encontrada: {OBS_WS_CONFIG}") from exc
    if not cfg.get("server_enabled"):
        raise ObsError(
            "OBS WebSocket está desligado. Rode `redemoinho install` e abra o OBS."
        )
    return cfg


def auth_string(password: str, salt: str, challenge: str) -> str:
    secret = base64.b64encode(
        hashlib.sha256((password + salt).encode()).digest()
    ).decode()
    return base64.b64encode(
        hashlib.sha256((secret + challenge).encode()).digest()
    ).decode()


def port_open(host: str, port: int, timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_port(host: str, port: int, timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if port_open(host, port):
            return
        time.sleep(0.25)
    raise ObsError(f"OBS WebSocket não abriu em {host}:{port}")


class Obs:
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or config.load()["obs"]
        self.host = self.cfg.get("host", "127.0.0.1")
        self.port = int(self.cfg.get("port", 4455))
        self._ws_cfg = ws_config()
        self._ws = None
        self._lock = threading.RLock()
        self._item_ids: dict[tuple[str, str], int] = {}

    def _connect(self):
        if self._ws is not None:
            return self._ws
        url = f"ws://{self.host}:{self.port}"
        ws = connect(url, open_timeout=4)
        try:
            hello = json.loads(ws.recv())
            if hello.get("op") != 0:
                raise ObsError("resposta inesperada do OBS WebSocket")
            identify = {"rpcVersion": 1, "eventSubscriptions": 0}
            auth = hello.get("d", {}).get("authentication")
            if auth:
                password = self._ws_cfg.get("server_password", "")
                identify["authentication"] = auth_string(
                    password, auth["salt"], auth["challenge"]
                )
            ws.send(json.dumps({"op": 1, "d": identify}))
            while True:
                message = json.loads(ws.recv())
                if message.get("op") == 2:
                    self._ws = ws
                    return ws
                if message.get("op") == 9:
                    raise ObsError(
                        f"autenticação recusada: {message.get('d', {}).get('error')}"
                    )
        except Exception:
            ws.close()
            raise

    def close(self) -> None:
        with self._lock:
            ws, self._ws = self._ws, None
            self._item_ids.clear()
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass

    def request(self, request_type: str, data: dict | None = None) -> dict:
        request_id = str(uuid.uuid4())
        payload = json.dumps(
            {
                "op": 6,
                "d": {
                    "requestType": request_type,
                    "requestData": data or {},
                    "requestId": request_id,
                },
            }
        )
        with self._lock:
            for attempt in range(2):
                try:
                    ws = self._connect()
                    ws.send(payload)
                    while True:
                        message = json.loads(ws.recv())
                        if (
                            message.get("op") == 7
                            and message.get("d", {}).get("requestId") == request_id
                        ):
                            status = message["d"].get("requestStatus", {})
                            if not status.get("result"):
                                raise ObsError(
                                    f"{request_type}: {status.get('comment', 'falhou')}"
                                )
                            return message["d"].get("responseData", {})
                except ObsError:
                    raise
                except Exception as exc:
                    self.close()
                    if attempt == 1:
                        raise ObsError(f"falha na conexão com o OBS: {exc}") from exc
        raise ObsError(f"{request_type}: sem resposta do OBS")

    def scene(self, name: str) -> None:
        self.request("SetCurrentProgramScene", {"sceneName": name})

    def source_active(self, name: str) -> bool | None:
        """Whether the source is producing frames; None when the OBS version cannot tell.

        `GetSourceActive` reports `videoActive` (frames) and `videoShowing` (on screen).
        A v4l2 card that stopped delivering frames keeps the device open but reports
        `videoActive: false`; that is the camera stall this tool must surface."""
        try:
            data = self.request("GetSourceActive", {"sourceName": name})
        except ObsError:
            return None
        for key in ("videoActive", "outputActive"):
            if key in data:
                return bool(data[key])
        return None

    def record(self, action: str) -> dict:
        mapping = {
            "start": "StartRecord",
            "stop": "StopRecord",
            "toggle": "ToggleRecord",
            "pause": "PauseRecord",
            "resume": "ResumeRecord",
            "toggle_pause": "ToggleRecordPause",
        }
        if action == "status":
            return self.request("GetRecordStatus")
        if action not in mapping:
            raise ObsError(f"ação de gravação desconhecida: {action}")
        return self.request(mapping[action])

    def set_record_dir(self, path: str) -> None:
        """Folder of the next recordings. Newer obs-websocket has a request for it; older ones
        only the profile parameter (both change the same setting)."""
        try:
            self.request("SetRecordDirectory", {"recordDirectory": path})
        except ObsError:
            self.request(
                "SetProfileParameter",
                {
                    "parameterCategory": "SimpleOutput",
                    "parameterName": "FilePath",
                    "parameterValue": path,
                },
            )

    def media_restart(self, input_name: str) -> None:
        self.request(
            "TriggerMediaInputAction",
            {
                "inputName": input_name,
                "mediaAction": "OBS_WEBSOCKET_MEDIA_INPUT_ACTION_RESTART",
            },
        )

    def set_collection(self, name: str) -> None:
        self.request("SetCurrentSceneCollection", {"sceneCollectionName": name})

    def set_profile(self, name: str) -> None:
        self.request("SetCurrentProfile", {"profileName": name})

    def fit_camera(
        self,
        scene: str = obs_layout.CAMERA_SCENE,
        source: str = obs_layout.CAMERA_SOURCE,
        width: int = 1920,
        height: int = 1080,
    ) -> None:
        """Pin the capture card to the full canvas and force 1080p YUYV.

        Done over the WebSocket at every start: the OBS collection file is rewritten by
        the running OBS on exit, so editing it from outside does not stick. The v4l2
        plugin stores pixelformat/resolution/framerate as packed integers. `scene` is the
        nested scene "Câmera" that holds the capture.
        """
        self.set_input_settings(
            source,
            {
                "input": 0,
                "pixelformat": 0x56595559,  # YUYV
                "resolution": (width << 16) | height,
                "framerate": (1 << 16) | obs_layout.CAMERA_FPS,
            },
        )
        item_id = self.item_id(scene, source)
        self.request(
            "SetSceneItemTransform",
            {
                "sceneName": scene,
                "sceneItemId": item_id,
                "sceneItemTransform": {
                    "positionX": width / 2,
                    "positionY": height / 2,
                    "rotation": 0.0,
                    "scaleX": 1.0,
                    "scaleY": 1.0,
                    "alignment": 0,
                    "boundsType": "OBS_BOUNDS_SCALE_INNER",
                    "boundsAlignment": 0,
                    "boundsWidth": float(width),
                    "boundsHeight": float(height),
                    "cropLeft": 0,
                    "cropRight": 0,
                    "cropTop": 0,
                    "cropBottom": 0,
                },
            },
        )

    def set_camera_layout(
        self, layout: str, scene: str = obs_layout.PROGRAM, ink: bool | None = None
    ) -> None:
        """Camera item of Program: "full" frame, "corner" (medium, lower right) or "off"; "desktop"
        is off without the ink layer. The scene table owns `ink`; the default only keeps the old
        callers (start and doctor) working."""
        width, height = obs_layout.CANVAS
        if ink is None:
            # The board is captured as a whole and the Ink layer lays everything on it that is
            # not black over the camera. With the camera full, the board only carries the
            # "CÂMERA" label, so the layer is off there, and off on the desktop (no color key
            # over it); elsewhere it is the drawing.
            ink = layout in ("off", "corner")
        if layout in ("off", "corner", "full", "desktop"):
            try:
                self.set_item_enabled(scene, obs_layout.DESKTOP, layout == "desktop")
            except ObsError as exc:  # collection installed before this capture existed
                _log(f"sem captura com ponteiro ({exc}); rode `redemoinho install`")
        item_id = self.item_id(scene, obs_layout.CAMERA_SCENE)
        if layout in ("off", "corner", "full", "desktop"):
            self.set_item_enabled(scene, obs_layout.INK_SCENE, ink)
        if layout in ("off", "desktop"):
            self.set_item_enabled(scene, obs_layout.CAMERA_SCENE, False)
            return
        if layout == "corner":
            scale, alignment = obs_layout.CORNER_SCALE, 10  # bottom + right
            x, y = width - obs_layout.CORNER_MARGIN, height - obs_layout.CORNER_MARGIN
        elif layout == "full":
            scale, alignment, x, y = 1.0, 5, 0.0, 0.0  # top + left
        else:
            raise ObsError(f"layout de câmera desconhecido: {layout}")
        self.request(
            "SetSceneItemTransform",
            {
                "sceneName": scene,
                "sceneItemId": item_id,
                "sceneItemTransform": {
                    "positionX": float(x),
                    "positionY": float(y),
                    "rotation": 0.0,
                    "scaleX": scale,
                    "scaleY": scale,
                    "alignment": alignment,
                    "boundsType": "OBS_BOUNDS_NONE",
                    "cropLeft": 0,
                    "cropRight": 0,
                    "cropTop": 0,
                    "cropBottom": 0,
                },
            },
        )
        self.set_item_enabled(scene, obs_layout.CAMERA_SCENE, True)

    def set_input_settings(self, name: str, settings: dict, overlay: bool = True) -> None:
        self.request(
            "SetInputSettings",
            {"inputName": name, "inputSettings": settings, "overlay": overlay},
        )

    def item_id(self, scene: str, source: str) -> int:
        key = (scene, source)
        if key not in self._item_ids:
            data = self.request("GetSceneItemId", {"sceneName": scene, "sourceName": source})
            self._item_ids[key] = int(data["sceneItemId"])
        return self._item_ids[key]

    def set_input_volume(self, name: str, multiplier: float) -> None:
        self.request("SetInputVolume", {"inputName": name, "inputVolumeMul": float(multiplier)})

    def set_item_enabled(self, scene: str, source: str, enabled: bool) -> None:
        self.request(
            "SetSceneItemEnabled",
            {
                "sceneName": scene,
                "sceneItemId": self.item_id(scene, source),
                "sceneItemEnabled": bool(enabled),
            },
        )

    def scene_items(self, scene: str) -> list[dict]:
        """Items of a scene from bottom to top, as {name, enabled}."""
        listing = self.request("GetSceneItemList", {"sceneName": scene})
        items = sorted(listing.get("sceneItems", []), key=lambda i: i.get("sceneItemIndex", 0))
        return [
            {"name": i["sourceName"], "enabled": bool(i.get("sceneItemEnabled"))} for i in items
        ]

    def ensure_program(self, name: str) -> bool:
        """Put `name` back on air if anything else is (e.g. a click on a nested scene in the OBS
        dock, which would hide the screen, ink and curtain layers). True when it had to change."""
        current = self.request("GetCurrentProgramScene").get("currentProgramSceneName")
        if current == name:
            return False
        self.request("SetCurrentProgramScene", {"sceneName": name})
        return True
