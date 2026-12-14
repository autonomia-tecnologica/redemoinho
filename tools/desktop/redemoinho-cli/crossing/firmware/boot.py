# The managed machine must see only a USB keyboard and mouse named "KVM Hub": no drive,
# serial or MIDI.
#
# Absolute mouse (X/Y in 0..32767): macOS treats it as a position, without pointer
# acceleration. Base descriptor validated on macOS (adafruit/circuitpython#5461) and in
# the jins-tkomoda sample (Sonoma 14.1).
#
# To edit the files again, boot into safe mode (BOOT button right after reset).

import storage
import supervisor
import usb_cdc
import usb_hid
import usb_midi

ABS_MOUSE = bytes((
    0x05, 0x01,          # Usage Page (Generic Desktop)
    0x09, 0x02,          # Usage (Mouse)
    0xA1, 0x01,          # Collection (Application)
    0x09, 0x01,          #   Usage (Pointer)
    0xA1, 0x00,          #   Collection (Physical)
    0x85, 0x0B,          #     Report ID (11)
    0x05, 0x09,          #     Usage Page (Button)
    0x19, 0x01,          #     Usage Minimum (1)
    0x29, 0x05,          #     Usage Maximum (5)
    0x15, 0x00,          #     Logical Minimum (0)
    0x25, 0x01,          #     Logical Maximum (1)
    0x95, 0x05,          #     Report Count (5)
    0x75, 0x01,          #     Report Size (1)
    0x81, 0x02,          #     Input (Data,Var,Abs)
    0x75, 0x03,          #     Report Size (3)
    0x95, 0x01,          #     Report Count (1)
    0x81, 0x03,          #     Input (Const,Array,Abs)
    0x05, 0x01,          #     Usage Page (Generic Desktop)
    0x09, 0x30,          #     Usage (X)
    0x09, 0x31,          #     Usage (Y)
    0x15, 0x00,          #     Logical Minimum (0)
    0x26, 0xFF, 0x7F,    #     Logical Maximum (32767)
    0x75, 0x10,          #     Report Size (16)
    0x95, 0x02,          #     Report Count (2)
    0x81, 0x02,          #     Input (Data,Var,Abs) -> absolute
    0x09, 0x38,          #     Usage (Wheel)
    0x15, 0x81,          #     Logical Minimum (-127)
    0x25, 0x7F,          #     Logical Maximum (127)
    0x75, 0x08,          #     Report Size (8)
    0x95, 0x01,          #     Report Count (1)
    0x81, 0x06,          #     Input (Data,Var,Rel)
    0xC0,                #   End Collection
    0xC0,                # End Collection
))

absolute_mouse = usb_hid.Device(
    report_descriptor=ABS_MOUSE,
    usage_page=0x01,
    usage=0x02,
    report_ids=(0x0B,),
    in_report_lengths=(6,),
    out_report_lengths=(0,),
)

supervisor.set_usb_identification(manufacturer="Redemoinho", product="KVM Hub")
usb_hid.enable((usb_hid.Device.KEYBOARD, absolute_mouse))
storage.disable_usb_drive()
usb_cdc.disable()
usb_midi.disable()
