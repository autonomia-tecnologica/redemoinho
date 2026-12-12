#!/usr/bin/env python3
"""Generate the static assets used by teach-helper."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FONT = ASSETS / "fonts" / "Quicksand.ttf"
DARK = "#0B0714"
LAVENDER = "#C4B5FD"
PURPLE = "#7C3AED"


def face(size: int, weight: int = 600) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    try:
        font.set_variation_by_axes([weight])
    except Exception:
        pass
    return font


def camera_off() -> None:
    im = Image.new("RGB", (1920, 1080), DARK)
    draw = ImageDraw.Draw(im)
    logo = Image.open(ASSETS / "at-logo-dark.png").convert("RGBA")
    width = 620
    logo = logo.resize((width, round(logo.height * width / logo.width)), Image.LANCZOS)
    im.paste(logo, ((1920 - logo.width) // 2, 300), logo)
    draw.text(
        (960, 700),
        "câmera HDMI",
        font=face(56, 600),
        fill=LAVENDER,
        anchor="mm",
    )
    draw.text(
        (960, 770),
        "conecte a captura e escolha o dispositivo em Câmera (HDMI)",
        font=face(26, 500),
        fill="#9CA3AF",
        anchor="mm",
    )
    draw.text(
        (960, 830),
        "atalho: Ctrl+1",
        font=face(24, 500),
        fill=PURPLE,
        anchor="mm",
    )
    im.save(ASSETS / "camera-off.png")


def main() -> None:
    camera_off()
    print(f"ok: {ASSETS / 'camera-off.png'}")


if __name__ == "__main__":
    main()
