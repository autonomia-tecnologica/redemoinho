# bme280_raw.py — leitura do BME280 por registros crus (sem depender de driver).
#
# Uso: ler o sensor com qualquer MicroPython que tenha I2C. Não precisa de
# biblioteca externa — o BME280 é lido direto nos registros 0x88/0xD0/0xF7.
#
# Onde foi validado (28/10/2026): M5StickC com SDA=GPIO25/SCL=GPIO26,
# endereço 0x76 — chipid 0x60, leitura ok (Temp/Pressão/Umidade).
# Serviu para isolar que o BME280 do e-ink badge está SÃO; o problema
# está no I2C0 do badge (nem o RTC interno aparece), não no sensor.
#
# Se for usar no badge (Badger 2350): SDA=GPIO4, SCL=GPIO5.

from machine import Pin, I2C
import time, struct

ADDR = 0x76                 # BME280 (0x77 se o fio de endereço estiver alto)
SDA_PIN = 25                # M5StickC: 25 / Badger: 4
SCL_PIN = 26                # M5StickC: 26 / Badger: 5
FREQ = 100000

i2c = I2C(0, sda=Pin(SDA_PIN), scl=Pin(SCL_PIN), freq=FREQ)

print("chipid:", hex(i2c.readfrom_mem(ADDR, 0xD0, 1)[0]))


def get_calib():
    cal = i2c.readfrom_mem(ADDR, 0x88, 24)
    t1 = struct.unpack("<H", cal[0:2])[0]
    t2 = struct.unpack("<h", cal[2:4])[0]
    t3 = struct.unpack("<h", cal[4:6])[0]
    p1 = struct.unpack("<H", cal[6:8])[0]
    p2 = struct.unpack("<h", cal[8:10])[0]
    p3 = struct.unpack("<h", cal[10:12])[0]
    p4 = struct.unpack("<h", cal[12:14])[0]
    p5 = struct.unpack("<h", cal[14:16])[0]
    p6 = struct.unpack("<h", cal[16:18])[0]
    p7 = struct.unpack("<h", cal[18:20])[0]
    p8 = struct.unpack("<h", cal[20:22])[0]
    p9 = struct.unpack("<h", cal[22:24])[0]
    h1 = i2c.readfrom_mem(ADDR, 0xA1, 1)[0]
    eh = i2c.readfrom_mem(ADDR, 0xE1, 7)
    h2 = struct.unpack("<h", eh[0:2])[0]
    h3 = eh[2]
    h4 = (eh[3] << 4) | (eh[4] & 0x0F)
    h5 = (eh[5] << 4) | (eh[4] >> 4)
    h6 = eh[6]
    return (t1, t2, t3, p1, p2, p3, p4, p5, p6, p7, p8, p9, h1, h2, h3, h4, h5, h6)


def comp_temp(adc, cal):
    t1, t2, t3 = cal[0], cal[1], cal[2]
    v1 = ((adc >> 3) - (t1 << 1)) * t2 >> 11
    v2 = ((((adc >> 4) - t1) * ((adc >> 4) - t1)) >> 12) * t3 >> 14
    t = v1 + v2
    return t, ((t * 5 + 128) >> 8) / 100.0


def comp_press(adc, cal, t):
    p1, p2, p3, p4, p5, p6, p7, p8, p9 = cal[3], cal[4], cal[5], cal[6], cal[7], cal[8], cal[9], cal[10], cal[11]
    v1 = (t >> 1) - 64000
    v2 = (((v1 >> 2) ** 2) >> 11) * p6 >> 2
    v2 = v2 + ((v1 * p5) << 1)
    v2 = (v2 >> 2) + (p4 << 16)
    v1 = (((p3 * (((v1 >> 2) ** 2) >> 13)) >> 3) + ((p2 * v1) >> 1)) >> 18
    v1 = ((32768 + v1) * p1) >> 15
    if v1 == 0:
        return 0, 0
    p = (1048576 - adc - (v2 >> 12)) * 3125
    if p < 0x80000000:
        p = (p << 1) // v1
    else:
        p = (p // v1) * 2
    v1 = p9 * (((p >> 3) ** 2) >> 13) >> 12
    v2 = (p8 * (p >> 2)) >> 13
    p += ((v1 + v2 + p7) >> 4)
    return p, p / 100.0


def comp_hum(adc, cal, t):
    h1, h2, h3, h4, h5, h6 = cal[12], cal[13], cal[14], cal[15], cal[16], cal[17]
    v1 = (t - 76800)
    v1 = (((((adc << 14) - (h4 << 20) - (h5 * v1)) + 16384) >> 15) * (((((((v1 * h6) >> 10) * (((v1 * h3) >> 11) + 32768)) >> 10) + 2097152) * h2 + 8192) >> 14))
    v1 = v1 - (((((v1 >> 15) ** 2) >> 7) * h1) >> 4)
    v1 = 0 if v1 < 0 else v1
    v1 = 419430400 if v1 > 419430400 else v1
    return v1 >> 12, (v1 >> 12) / 1024.0


cal = get_calib()
print("calib OK")

# modo normal, oversample 1x, standby 0.5ms
i2c.writeto_mem(ADDR, 0xF2, b"\x01")   # ctrl_hum: osrs_h=1
i2c.writeto_mem(ADDR, 0xF4, b"\x27")   # ctrl_meas: osrs_t=1, osrs_p=1, mode=11

time.sleep_ms(100)

d = i2c.readfrom_mem(ADDR, 0xF7, 8)
press_raw = ((d[0] << 12) | (d[1] << 4) | (d[2] >> 4))
temp_raw = ((d[3] << 12) | (d[4] << 4) | (d[5] >> 4))
hum_raw = ((d[6] << 8) | d[7])

t_fine, temp_c = comp_temp(temp_raw, cal)
p_pa, press_hpa = comp_press(press_raw, cal, t_fine)
_, hum_pct = comp_hum(hum_raw, cal, t_fine)

print("=== LEITURA BME280 ===")
print("Temp:      %.2f C" % temp_c)
print("Pressao:   %.2f hPa" % press_hpa)
print("Umidade:   %.2f %%" % hum_pct)