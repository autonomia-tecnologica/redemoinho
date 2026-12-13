#!/usr/bin/env python3
"""Build the closed OBS collection for teach-helper."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
OUT = ROOT / "obs" / "teach-helper.json"
PROFILE = ROOT / "obs" / "profile" / "basic.ini"
sys.path.insert(0, str(ROOT))
from teach import layout as L  # noqa: E402

W, H = 1920, 1080
OBS_VER = 537001986
CANVAS_UUID = "6c69626f-6273-4c00-9d88-c5136d61696e"


def uid() -> str:
    return str(uuid.uuid4())


def source(
    name: str,
    sid: str,
    settings: dict,
    *,
    mixers: int = 0,
    filters: list[dict] | None = None,
    volume: float = 1.0,
    muted: bool = False,
) -> dict:
    return {
        "prev_ver": OBS_VER,
        "name": name,
        "uuid": uid(),
        "id": sid,
        "versioned_id": sid,
        "settings": settings,
        "filters": filters or [],
        "mixers": mixers,
        "sync": 0,
        "flags": 0,
        "volume": volume,
        "balance": 0.5,
        "enabled": True,
        "muted": muted,
        "push-to-mute": False,
        "push-to-mute-delay": 0,
        "push-to-talk": False,
        "push-to-talk-delay": 0,
        "hotkeys": {},
        "deinterlace_mode": 0,
        "deinterlace_field_order": 0,
        "monitoring_type": 0,
        "private_settings": {},
    }


def item(name: str, source_uuid: str, item_id: int = 1, fit: bool = False) -> dict:
    d = {
        "name": name,
        "source_uuid": source_uuid,
        "visible": True,
        "locked": False,
        "rot": 0.0,
        "scale_ref": {"x": W, "y": H},
        "align": 0,
        "bounds_type": 0,
        "bounds_align": 0,
        "bounds_crop": False,
        "crop_left": 0,
        "crop_top": 0,
        "crop_right": 0,
        "crop_bottom": 0,
        "id": item_id,
        "group_item_backup": False,
        "pos": {"x": W / 2, "y": H / 2},
        "pos_rel": {"x": 0.0, "y": 0.0},
        "scale": {"x": 1.0, "y": 1.0},
        "scale_rel": {"x": 1.0, "y": 1.0},
        "bounds": {"x": 0.0, "y": 0.0},
        "bounds_rel": {"x": 0.0, "y": 0.0},
        "scale_filter": "disable",
        "blend_method": "default",
        "blend_type": "normal",
        "show_transition": {"duration": 0},
        "hide_transition": {"duration": 0},
        "private_settings": {},
    }
    if fit:  # ajusta ao quadro inteiro (scale to inner), sem cortar, qualquer resolução da fonte
        d["bounds_type"] = 2
        d["bounds"] = {"x": float(W), "y": float(H)}
        d["bounds_rel"] = {"x": 1.0, "y": 1.0}
        d["locked"] = True  # evita arrastar/redimensionar sem querer na prévia do OBS
    return d


def scene(name: str, items: list[dict]) -> dict:
    max_id = max((i["id"] for i in items), default=0)
    hotkeys = {"OBSBasic.SelectScene": []}
    for i in items:
        hotkeys[f"libobs.show_scene_item.{i['id']}"] = []
        hotkeys[f"libobs.hide_scene_item.{i['id']}"] = []
    result = source(
        name,
        "scene",
        {"id_counter": max_id + 1, "custom_size": False, "items": items},
    )
    result["hotkeys"] = hotkeys
    result["canvas_uuid"] = CANVAS_UUID
    return result


def build_scenes() -> tuple[list[dict], list[dict]]:
    """Return (sources, scenes): one scene "Program" over two nested scenes."""
    screen = source(L.SCREEN, "pipewire-screen-capture-source", {"RestoreToken": "", "ShowCursor": L.POINTER[L.SCREEN]})
    # the portal fixes the pointer when the capture is created, so the desktop needs its own
    desktop = source(L.DESKTOP, "pipewire-screen-capture-source", {"RestoreToken": "", "ShowCursor": L.POINTER[L.DESKTOP]})
    camera = source(
        L.CAMERA_SOURCE,
        "v4l2_input",
        {
            "device_id": "/dev/video0",
            # o plugin v4l2 guarda estes três como inteiros empacotados; texto é ignorado
            # (cai em YUYV 640x480). YUYV fourcc; (largura<<16)|altura; (num<<16)|den do intervalo.
            "input": 0,
            "pixelformat": 0x56595559,  # YUYV; o MJPG da placa entrega 1º quadro inválido no OBS
            "resolution": (1920 << 16) | 1080,
            "framerate": (1 << 16) | L.CAMERA_FPS,
            "buffering": False,
        },
    )
    camera_off = source(
        L.CAMERA_OFF,
        "image_source",
        {"file": str(ASSETS / "camera-off.png"), "unload": False},
    )
    curtain = source(
        L.CURTAIN,
        "browser_source",
        {
            # a URL (com a porta) é definida pelo teach-helper no start
            "url": "http://127.0.0.1:0/curtain",
            "width": W,
            "height": H,
            "fps": 60,
            "css": "body { background-color: rgba(0, 0, 0, 0); margin: 0px auto; overflow: hidden; }",
            "shutdown": False,
            "restart_when_active": False,
            "reroute_audio": False,
        },
    )
    ink_key = source(
        L.INK_KEY,
        "color_key_filter_v2",
        {
            "key_color_type": "custom",
            "key_color": 4278190080,
            "similarity": 200,
            "smoothness": 80,
            "opacity": 1.0,
        },
    )
    camera_scene = scene(
        L.CAMERA_SCENE,
        [item(L.CAMERA_OFF, camera_off["uuid"], 1), item(L.CAMERA_SOURCE, camera["uuid"], 2, fit=True)],
    )
    # the key filter sits on the nested scene: over the board it is identity, over the camera black drops out
    ink_scene = scene(L.INK_SCENE, [item(L.SCREEN, screen["uuid"], 1)])
    ink_scene["filters"] = [ink_key]
    program = scene(
        L.PROGRAM,
        [
            item(L.SCREEN, screen["uuid"], 1),
            item(L.CAMERA_SCENE, camera_scene["uuid"], 2),
            item(L.INK_SCENE, ink_scene["uuid"], 3),
            {**item(L.DESKTOP, desktop["uuid"], 5), "visible": False},
            item(L.CURTAIN, curtain["uuid"], 4),
        ],
    )
    sources = [screen, desktop, camera, camera_off, curtain]
    scenes = [program, camera_scene, ink_scene]
    return sources, scenes


def build_collection() -> dict:
    sources, scenes = build_scenes()
    # Gravamos só o microfone: o áudio do desktop fica mutado e fora de todas as trilhas, para
    # não entrar na aula (e não mascarar as pausas na edição).
    desktop_audio = source(
        "Desktop Audio",
        "pulse_output_capture",
        {"device_id": "default"},
        mixers=0,
        muted=True,
    )
    mic = source(
        L.MIC_SOURCE,
        "pulse_input_capture",
        {"device_id": L.MIC_DEVICE},
        mixers=255,
        volume=L.MIC_VOLUME,
        filters=[
            # RNNoise, the same method as NoiseTorch, applied by OBS before the recording
            source(L.MIC_NOISE_FILTER, "noise_suppress_filter_v2", {"method": "rnnoise"}, mixers=255),
        ],
    )

    collection = {
        "name": "teach-helper",
        "DesktopAudioDevice1": desktop_audio,
        "AuxAudioDevice1": mic,
        "sources": [*sources, *scenes],
        "groups": [],
        "scene_order": [{"name": s["name"]} for s in scenes],
        "current_scene": L.PROGRAM,
        "current_program_scene": L.PROGRAM,
        "canvases": [],
        "current_transition": "Cut",
        "transition_duration": 0,
        "transitions": [],
        "quick_transitions": [
            {"name": "Cut", "duration": 0, "hotkeys": [], "id": 1, "fade_to_black": False},
            {"name": "Fade", "duration": 300, "hotkeys": [], "id": 2, "fade_to_black": False},
        ],
        "saved_projectors": [],
        "preview_locked": False,
        "scaling_enabled": False,
        "scaling_level": -23,
        "scaling_off_x": 0.0,
        "scaling_off_y": 0.0,
        "modules": {
            "scripts-tool": [],
            "output-timer": {
                "streamTimerHours": 0,
                "streamTimerMinutes": 0,
                "streamTimerSeconds": 30,
                "recordTimerHours": 0,
                "recordTimerMinutes": 0,
                "recordTimerSeconds": 30,
                "autoStartStreamTimer": False,
                "autoStartRecordTimer": False,
                "pauseRecordTimer": True,
            },
        },
        "resolution": {"x": W, "y": H},
        "version": 2,
    }

    return collection


PROFILE_TEXT = """[General]
Name=teach-helper

[Output]
Mode=Simple
FilenameFormatting=%CCYY-%MM-%DD %hh-%mm-%ss
DelayEnable=false
DelaySec=20
DelayPreserve=true
Reconnect=true
RetryDelay=2
MaxRetries=25
BindIP=default
IPFamily=IPv4+IPv6
NewSocketLoopEnable=false
LowLatencyEnable=false

[Stream1]
IgnoreRecommended=false
EnableMultitrackVideo=false
MultitrackVideoMaximumAggregateBitrateAuto=true
MultitrackVideoMaximumVideoTracksAuto=true

[SimpleOutput]
FilePath=@RECORD_DIR@
RecFormat2=hybrid_mp4
VBitrate=6000
ABitrate=192
UseAdvanced=false
Preset=veryfast
NVENCPreset2=p5
RecQuality=HQ
RecRB=false
RecRBTime=20
RecRBSize=512
RecRBPrefix=Replay
StreamAudioEncoder=aac
RecAudioEncoder=libfdk_aac
RecTracks=1
StreamEncoder=x264
RecEncoder=obs_x264

[Video]
BaseCX=1920
BaseCY=1080
OutputCX=1920
OutputCY=1080
FPSType=0
FPSCommon=60
FPSInt=60
FPSNum=60
FPSDen=1
ScaleType=bicubic
ColorFormat=NV12
ColorSpace=709
ColorRange=Partial
SdrWhiteLevel=300
HdrNominalPeakLevel=1000

[Audio]
MonitoringDeviceId=default
MonitoringDeviceName=Default
SampleRate=48000
ChannelSetup=Stereo
MeterDecayRate=23.53
PeakMeterType=0

[Panels]
CookieId=TH000000000000001
"""


def main() -> None:
    if not (ASSETS / "camera-off.png").exists():
        raise SystemExit("missing assets/camera-off.png; run make_assets.py first")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build_collection(), indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    PROFILE.parent.mkdir(parents=True, exist_ok=True)
    record_dir = Path.home() / "Videos" / "Autonomia Tecnológica"  # the person's own folder, not a repo path
    PROFILE.write_text(PROFILE_TEXT.replace("@RECORD_DIR@", str(record_dir)), encoding="utf-8")
    print(f"ok: {OUT}")
    print(f"ok: {PROFILE}")


if __name__ == "__main__":
    main()
