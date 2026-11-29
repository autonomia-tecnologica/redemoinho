import badger2040
import machine
import os
import pngdec
import qrcode
import time

WIDTH = badger2040.WIDTH
HEIGHT = badger2040.HEIGHT

WIFI_FILE = "/wifi.txt"
QUOTES_FILE = "/quotes.txt"
CLOCK_FILE = "/clock.txt"
IMAGE_DIR = "/paisagens"
IMAGE_CAPTIONS_FILE = "/paisagens.txt"
IMAGE_STATE_FILE = "/image_state.txt"
WIFI_DISPLAY_SECONDS = 10
QUOTE_DISPLAY_SECONDS = 15
IMAGE_DISPLAY_SECONDS = 60
CLOCK_SAVE_SECONDS = 60
MIN_VALID_YEAR = 2024

display = badger2040.Badger2040()
display.led(128)
display.set_font("bitmap8")

qr = qrcode.QRCode()
png = pngdec.PNG(display.display)


def load_wifi():
    ssid, password = "SSID-EXEMPLO", "senha-exemplo-123"
    try:
        with open(WIFI_FILE) as f:
            lines = [line.strip() for line in f.readlines()]
        if len(lines) >= 1 and lines[0]:
            ssid = lines[0]
        if len(lines) >= 2 and lines[1]:
            password = lines[1]
    except OSError:
        pass
    return ssid, password


def load_quotes():
    quotes = []
    try:
        with open(QUOTES_FILE) as f:
            for line in f:
                line = line.strip()
                if not line or "|" not in line:
                    continue
                text, author = line.split("|", 1)
                quotes.append((text, author))
    except OSError:
        pass
    if not quotes:
        quotes = [("Sem frases cadastradas em /quotes.txt", "")]
    return quotes


def read_saved_clock():
    try:
        with open(CLOCK_FILE) as f:
            values = [int(part) for part in f.read().split()]
        if len(values) == 8 and values[0] >= MIN_VALID_YEAR:
            return tuple(values)
    except (OSError, ValueError):
        pass
    return None


def save_clock():
    try:
        values = machine.RTC().datetime()
        if values[0] < MIN_VALID_YEAR:
            return
        with open(CLOCK_FILE, "w") as f:
            f.write(" ".join(str(v) for v in values))
    except OSError:
        pass


def clock_key(values):
    # (ano, mês, dia, hora, minuto, segundo), ignorando o campo weekday.
    return (values[0], values[1], values[2], values[4], values[5], values[6])


def restore_clock():
    saved = read_saved_clock()
    if saved is None:
        return
    current = machine.RTC().datetime()
    # Sem bateria no RTC, a placa volta para 2021 ao perder energia.
    # Se o relógio atual for inválido ou anterior ao último salvo, retoma do arquivo.
    if current[0] < MIN_VALID_YEAR or clock_key(current) < clock_key(saved):
        machine.RTC().datetime(saved)


def wrap_text(text, size, max_width):
    words = text.split(" ")
    lines = []
    current = ""
    for word in words:
        trial = (current + " " + word).strip()
        if display.measure_text(trial, size) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_clock():
    t = time.localtime()
    hh = "{:02d}:{:02d}".format(t[3], t[4])
    date_str = "{:02d}/{:02d}/{:04d}".format(t[2], t[1], t[0])

    display.set_pen(15)
    display.clear()
    display.set_pen(0)

    size = 6
    w = display.measure_text(hh, size)
    display.text(hh, (WIDTH - w) // 2, 35, WIDTH, size)

    size2 = 3
    w2 = display.measure_text(date_str, size2)
    display.text(date_str, (WIDTH - w2) // 2, 95, WIDTH, size2)

    display.set_update_speed(badger2040.UPDATE_FAST)
    display.update()


def draw_wifi():
    ssid, password = load_wifi()
    qr_text = "WIFI:T:WPA;S:{};P:{};;".format(ssid, password)

    display.set_pen(15)
    display.clear()
    display.set_pen(0)

    display.text("Wi-Fi Convidados", 8, 4, WIDTH, 2)
    display.line(0, 20, WIDTH, 20)

    qr.set_text(qr_text)
    w, h = qr.get_size()
    module_size = 100 // w
    qr_size = module_size * w
    ox, oy = 8, 26

    display.set_pen(0)
    for x in range(w):
        for y in range(h):
            if qr.get_module(x, y):
                display.rectangle(ox + x * module_size, oy + y * module_size, module_size, module_size)

    tx = ox + qr_size + 10
    display.text("Rede:", tx, 30, WIDTH - tx, 2)
    display.text(ssid, tx, 48, WIDTH - tx, 2)
    display.text("Senha:", tx, 70, WIDTH - tx, 2)
    display.text(password, tx, 88, WIDTH - tx, 2)

    display.update()


def draw_quote():
    quotes = load_quotes()
    yearday = time.localtime()[7]
    text, author = quotes[yearday % len(quotes)]

    display.set_pen(15)
    display.clear()
    display.set_pen(0)

    size = 2
    margin = 10
    max_width = WIDTH - margin * 2
    lines = wrap_text(text, size, max_width)

    total_height = len(lines) * 16
    y = max(10, (HEIGHT - total_height) // 2 - 8)
    for line in lines:
        w = display.measure_text(line, size)
        display.text(line, (WIDTH - w) // 2, y, WIDTH, size)
        y += 16

    if author:
        author_text = "- " + author
        size_a = 1
        w = display.measure_text(author_text, size_a)
        display.text(author_text, WIDTH - w - margin, HEIGHT - 14, WIDTH, size_a)

    display.update()


def load_images():
    try:
        return sorted(
            name for name in os.listdir(IMAGE_DIR) if name.lower().endswith(".png")
        )
    except OSError:
        return []


def load_image_captions():
    captions = {}
    try:
        with open(IMAGE_CAPTIONS_FILE) as f:
            for line in f:
                line = line.strip()
                if "|" in line:
                    name, caption = line.split("|", 1)
                    captions[name] = caption
    except OSError:
        pass
    return captions


def load_image_index():
    try:
        with open(IMAGE_STATE_FILE) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


def save_image_index(index):
    try:
        with open(IMAGE_STATE_FILE, "w") as f:
            f.write(str(index))
    except OSError:
        pass


def wait_for_release(button):
    while display.pressed(button):
        time.sleep(0.02)


def draw_image(index):
    images = load_images()
    if not images:
        display.set_pen(15)
        display.clear()
        display.set_pen(0)
        display.text("Sem imagens em /paisagens", 8, 52, WIDTH, 2)
        display.update()
        return 0

    index %= len(images)
    name = images[index]
    try:
        png.open_file(IMAGE_DIR + "/" + name)
        png.decode()
    except (OSError, RuntimeError):
        display.set_pen(15)
        display.clear()
        display.set_pen(0)
        display.text("Erro ao abrir " + name, 8, 52, WIDTH, 2)
        display.update()
        return index

    caption = load_image_captions().get(name, "")
    if caption:
        display.set_pen(15)
        display.rectangle(0, HEIGHT - 16, WIDTH, 16)
        display.set_pen(0)
        display.text(caption, 4, HEIGHT - 12, WIDTH - 8, 1)

    display.set_update_speed(badger2040.UPDATE_NORMAL)
    display.update()
    return index


mode = "clock"
revert_at = 0
last_clock_minute = -1
images = load_images()
image_index = load_image_index()

restore_clock()

draw_clock()
last_clock_minute = time.localtime()[4]
last_clock_save = time.time()
save_clock()

while True:
    display.keepalive()

    if time.time() - last_clock_save >= CLOCK_SAVE_SECONDS:
        save_clock()
        last_clock_save = time.time()

    if display.pressed(badger2040.BUTTON_A):
        draw_wifi()
        mode = "wifi"
        revert_at = time.time() + WIFI_DISPLAY_SECONDS

    elif display.pressed(badger2040.BUTTON_B):
        draw_quote()
        mode = "quote"
        revert_at = time.time() + QUOTE_DISPLAY_SECONDS

    elif display.pressed(badger2040.BUTTON_C):
        if mode == "image" and images:
            image_index = (image_index + 1) % len(images)
        image_index = draw_image(image_index)
        save_image_index(image_index)
        mode = "image"
        revert_at = time.time() + IMAGE_DISPLAY_SECONDS
        wait_for_release(badger2040.BUTTON_C)

    if mode == "image" and images:
        if display.pressed(badger2040.BUTTON_UP):
            image_index = (image_index - 1) % len(images)
            image_index = draw_image(image_index)
            save_image_index(image_index)
            revert_at = time.time() + IMAGE_DISPLAY_SECONDS
            wait_for_release(badger2040.BUTTON_UP)
        elif display.pressed(badger2040.BUTTON_DOWN):
            image_index = (image_index + 1) % len(images)
            image_index = draw_image(image_index)
            save_image_index(image_index)
            revert_at = time.time() + IMAGE_DISPLAY_SECONDS
            wait_for_release(badger2040.BUTTON_DOWN)

    if mode != "clock" and time.time() >= revert_at:
        draw_clock()
        mode = "clock"
        last_clock_minute = time.localtime()[4]

    if mode == "clock":
        current_minute = time.localtime()[4]
        if current_minute != last_clock_minute:
            draw_clock()
            last_clock_minute = current_minute

    time.sleep(0.05)
