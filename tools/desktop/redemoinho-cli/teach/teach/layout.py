"""Names of the single OBS scene "Program" and of what it is made of."""

PROGRAM = "Program"
SCREEN = "Tela (DP-2)"  # the one PipeWire capture; the "Lousa" layer of Program
CAMERA_SCENE = "Câmera"  # nested scene: "Câmera indisponível" + "Câmera (HDMI)"
CAMERA_SOURCE = "Câmera (HDMI)"
CAMERA_OFF = "Câmera indisponível"
DESKTOP = "Desktop (ponteiro)"  # second capture of the same monitor, with the pointer (Ctrl+5)
INK_SCENE = "Ink"  # nested scene: the same capture with a black color key
INK_KEY = "Ink key"
CURTAIN = "Curtain"  # browser source, transparent, on top
# The one rule for the mouse pointer: it is recorded on the desktop (Ctrl+5) and nowhere else
# (camera, drawing, media). The portal fixes it per capture, hence one capture for each answer.
POINTER = {SCREEN: False, DESKTOP: True}
# bottom to top
PROGRAM_ITEMS = [SCREEN, CAMERA_SCENE, INK_SCENE, DESKTOP, CURTAIN]

# Camera item of Program: full frame, medium in the lower right corner (Ctrl+2), or hidden.
CANVAS = (1920, 1080)
CORNER_SCALE = 0.3  # 576x324: 75% of the first size (0.4, 768x432), which was too big over the drawing
CORNER_MARGIN = 32

# Frame rate asked of the capture card (v4l2). The card and the driver decide what it delivers
# at 1080p; the OBS output is 60 either way and repeats frames if the card gives less.
CAMERA_FPS = 60

# Microphone: the system default (the Fifine is the default input here). Pinning the PipeWire name
# `alsa_input.usb-0c76_USB_PnP_Audio_Device-00.pro-input-0` records digital silence (-91 dB):
# OBS does not find a source by that name. RNNoise runs in OBS, before the recording.
MIC_DEVICE = "default"
MIC_SOURCE = "Microfone"
MIC_VOLUME = 0.7  # the 70% the Fifine had on Windows; OBS volume is a linear multiplier (about -3 dB)
MIC_NOISE_FILTER = "Supressão de ruído"
