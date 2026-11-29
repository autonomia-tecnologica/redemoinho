import badger2040, time
from machine import Pin, I2C

badger2040.enable(True)
time.sleep(0.3)
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100000)

for n in range(32):
    devs = i2c.scan()
    print("[%02d] devs=%s" % (n, [hex(d) for d in devs]))
    time.sleep(0.4)