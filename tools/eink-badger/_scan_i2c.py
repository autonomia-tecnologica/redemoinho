import machine
from machine import Pin, I2C
import badger2040, time

print("== teste I2C apos reset ==")

pin_enable = None
try:
    # ENABLE_3V3 exposto pelo modulo?
    badger2040.enable(True)
    print("enable via badger2040 ok")
except Exception as e:
    print("enable via badger2040: %r" % e)

time.sleep(0.3)

for freq in (100000, 20000):
    try:
        i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=freq)
        devs = i2c.scan()
        print("I2C0 @%dkHz scan: %s" % (freq // 1000, [hex(d) for d in devs]))
        for addr in (0x76, 0x77, 0x51):
            try:
                i2c.writeto(addr, b"\xD0")
                rid = i2c.readfrom(addr, 1)
                print("  0x%02X chipid=0x%02X" % (addr, rid[0]))
            except Exception as e:
                print("  0x%02X: %r" % (addr, e))
    except Exception as e:
        print("I2C0 init err: %r" % e)

# estado dos pinos (pull interno)
for p in (4, 5):
    try:
        v = Pin(p, Pin.IN, Pin.PULL_UP).value()
        print("GP%d value=%d" % (p, v))
    except Exception as e:
        print("GP%d erro %r" % (p, e))
