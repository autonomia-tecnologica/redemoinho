# _pin_test.py — teste binário das trilhas de sinal chip -> conector Qw/St.
#
# Liga cada pino do I2C0 (GP4=SDA, GP5=SCL) como SAÍDA e segura ALTO/BAIXO por
# 8s, com o LED sincronizado por fase (para medir sem olhar o terminal):
#   fase 1: pisca 1x -> GP4 ALTO   (meça p3 e p4 do conector)
#   fase 2: pisca 2x -> GP4 BAIXO  (meça p3 e p4)
#   fase 3: pisca 3x -> GP5 ALTO   (meça p3 e p4)
#   fase 4: pisca 4x -> GP5 BAIXO  (meça p3 e p4)
# Multímetro: DCV 20, preto no GND do GPIO, vermelho em p3 e p4 do conector.
#   pino segue a ordem -> trilha e pino bons (o defeito é firmware/driver).
#   pino preso em ~2,8 V (não muda) -> trilha ou pino rompidos.

import badger2040, time
from machine import Pin, I2C

display = badger2040.Badger2040()
display.led(0)
badger2040.enable(True)
time.sleep(0.3)

PHASE_SECONDS = 8


def announce(n):
    for _ in range(n):
        display.led(255)
        time.sleep(0.25)
        display.led(0)
        time.sleep(0.25)


def phase(label, pin, value):
    announce(1 if value else 2)  # piscadas antes de segurar
    if pin == 4:
        n = 1 if value else 2
    else:
        n = 3 if value else 4
    # re-anuncia com o número da fase (1..4)
    display.led(0)
    for _ in range(n):
        display.led(255)
        time.sleep(0.15)
        display.led(0)
        time.sleep(0.15)
    print(">>> %s = %s (%ds) ... meca p3 e p4" % (label, "ALTO" if value else "BAIXO", PHASE_SECONDS))
    time.sleep(0.6)
    p = Pin(pin, Pin.OUT)
    p.value(value)
    time.sleep(PHASE_SECONDS)
    p.init(Pin.IN, Pin.PULL_UP)


phase("GP4 (SDA)", 4, 1)
phase("GP4 (SDA)", 4, 0)
phase("GP5 (SCL)", 5, 1)
phase("GP5 (SCL)", 5, 0)

print(">>> fim — restaurando I2C")
i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100000)
print("devs:", [hex(d) for d in i2c.scan()])