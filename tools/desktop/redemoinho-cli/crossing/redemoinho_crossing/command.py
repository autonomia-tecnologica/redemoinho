"""`redemoinho crossing`: `serve` takes the input to the target, `settings` opens the page."""

import os
import select
import subprocess
import time

from redemoinho_cli.ext import api

from . import channel, config, flash, text as text_input
from .edge import Edge
from .geometry import BUTTON_BITS, Layout, Pointer
from .keys import Keyboard
from .link import Link, LinkError, find_ports, pin_port, pinned_port
from .outputs import Session
from .wire import WaylandError

SEND_SECONDS = 0.008  # the board sends at most one report every 8 ms
TYPE_SECONDS = 0.012  # one HID report per interval, fixed, no human jitter
HEARTBEAT_SECONDS = 0.2
CHECK_SECONDS = 2.0
SCROLL_STEP = 15.0


class Crossing:
    """The state of the input: on the host until the strip is pushed, then on the target."""

    def __init__(self, edge, layout, link, speed, push_px, tell):
        self.edge, self.layout, self.link, self.speed, self.tell = edge, layout, link, speed, tell
        self.push_px = push_px
        self.keyboard = Keyboard()
        self.target = None
        self.inside = False
        self.push = self.scrolled = self.sent_at = 0.0
        self.buttons = 0
        self.dirty = False
        self.typing = []
        self.type_due = 0.0

    def enter(self):
        self.inside, self.push = True, 0.0

    def leave(self):
        self.inside = False
        if self.target:  # the pointer got away, so the lock did not hold
            self.go_back()

    def locked(self):
        pass

    def motion(self, dx, dy):
        if self.typing:
            return
        if self.target:
            if self.target.move(dx, dy, dragging=bool(self.buttons)):
                self.dirty = True
                if time.monotonic() - self.sent_at >= SEND_SECONDS:
                    self.flush()
            else:
                self.go_back()
        elif self.inside:
            self.push = max(0.0, self.push + self.layout.push(dx, dy))
            if self.push > 0 and self.push >= self.push_px:
                entry = self.edge.entry[0 if self.layout.horizontal else 1]
                self.target = Pointer(self.layout, entry, self.speed)
                self.edge.grab()
                self.flush()
                self.tell("crossing.to_target")

    def go_back(self):
        self.buttons = 0
        self.keyboard.clear()
        self.flush()
        self.link.keyboard(self.keyboard.report())
        self.edge.release(*self.layout.return_point(self.target))
        self.target, self.push = None, 0.0
        self.tell("crossing.to_host")

    def key(self, code, pressed):
        if not self.target:
            return
        if self.keyboard.leaves(code, pressed):
            self.go_back()
        elif self.keyboard.change(code, pressed):
            self.link.keyboard(self.keyboard.report())

    def button(self, code, pressed):
        if self.target and code in BUTTON_BITS:
            bit = BUTTON_BITS[code]
            self.buttons = self.buttons | bit if pressed else self.buttons & ~bit
            self.flush()

    def start_text(self, reports):
        if self.target:
            return False, "text.on_target"
        if self.typing:
            return False, "text.busy"
        if not reports:
            return False, "text.empty"
        self.typing = list(reports)
        self.type_due = time.monotonic()
        return True, "text.started"

    def scroll(self, value):
        if not self.target:
            return
        self.scrolled -= value / SCROLL_STEP  # HID counts up as positive
        steps = max(-127, min(127, int(self.scrolled)))
        if steps:
            self.scrolled -= steps
            self.flush(steps)

    def flush(self, wheel=0):
        if self.target:
            self.link.mouse(*self.target.absolute(), self.buttons, wheel)
            self.sent_at, self.dirty = time.monotonic(), False

    def tick(self):
        now = time.monotonic()
        if self.typing and now >= self.type_due:
            self.link.keyboard(self.typing.pop(0))
            self.type_due = now + TYPE_SECONDS
        age = now - self.sent_at
        if self.dirty and age >= SEND_SECONDS:
            self.flush()
        elif self.target and age >= HEARTBEAT_SECONDS:
            self.flush()
            self.link.keyboard(self.keyboard.report())

    def wait(self):
        """How long to sleep: exactly until the next report or position is due."""
        if self.typing:
            return max(0.0, self.type_due - time.monotonic())
        if not self.target:
            return CHECK_SECONDS
        if self.dirty:
            return max(0.0, SEND_SECONDS - (time.monotonic() - self.sent_at))
        return HEARTBEAT_SECONDS

    def run(self, changed, inbox=None):
        """Returns when the settings changed and the pointer is on the host."""
        checked = time.monotonic()
        while os.path.exists(self.link.path):
            watch = [self.edge.wl.socket] + ([inbox.socket] if inbox else [])
            ready = select.select(watch, [], [], self.wait())[0]
            if self.edge.wl.socket in ready:
                self.edge.wl.dispatch()
            if inbox and inbox.socket in ready:
                inbox.serve_one()
            self.tick()
            if not self.target and not self.typing and time.monotonic() - checked >= CHECK_SECONDS:
                if changed():
                    return
                checked = time.monotonic()
        raise LinkError("crossing.board_gone")


def wait_for_port(ctx, chosen, pin):
    """The service stays idle, and the host untouched, until its board is there.

    Every adapter of this model has the same name but for the serial number, so the first board
    seen alone is pinned and, with several and none pinned, nothing is written to any of them.
    """
    told = None
    while True:
        pinned = None if chosen else pinned_port(pin)
        wanted = chosen or pinned
        if wanted:
            if os.path.exists(wanted):
                return wanted
            message = ctx.t("crossing.waiting_port", port=wanted)
            if pinned:
                message += " " + ctx.t("crossing.change_board", file=pin)
        else:
            found = find_ports()
            if len(found) == 1:
                pin_port(pin, found[0])
                return found[0]
            message = (ctx.t("crossing.several", ports=", ".join(found), file=pin) if found
                       else ctx.t("crossing.waiting"))
        if message != told:
            ctx.out.say(message)
            told = message
        time.sleep(CHECK_SECONDS)


class Stored:
    """The settings in use: a broken file keeps the last good ones."""

    def __init__(self, ctx, path):
        self.ctx, self.path, self.good, self.seen = ctx, path, None, None

    def changed(self):
        return config.revision(self.path) != self.seen

    def read(self, monitors):
        """The settings to apply, or None when there is nothing safe to apply."""
        self.seen = config.revision(self.path)
        try:
            data = config.load(self.path)
            data = config.default(monitors) if data is None else data
            sized = [config.with_physical(item, data.get("crossing", {})) for item in monitors]
            self.good = config.validate(data, sized)
        except config.ConfigError as problem:
            self.ctx.out.error(self.ctx.t(str(problem), **problem.details))
        return self.good


def handle_text(crossing, request, ctx):
    if not isinstance(request, dict):
        return False, ctx.t("text.invalid")
    layout = request.get("layout", "us")
    try:
        reports = text_input.reports(request.get("text"), layout)
    except text_input.TextError as problem:
        return False, ctx.t(str(problem), **problem.details)
    started, key = crossing.start_text(reports)
    return started, ctx.t(key)


def serve(ctx, port):
    pin = api.settings_file("crossing").with_name("crossing.port")
    link = Link(wait_for_port(ctx, port, pin))
    stored = Stored(ctx, api.settings_file("crossing"))
    path = channel.socket_path()
    inbox = channel.Inbox(path) if path else None
    try:
        while True:
            session = Session()
            if session.missing():
                raise WaylandError("crossing.missing", names=", ".join(session.missing()))
            data = stored.read(session.monitors())
            output = data and next((o for o in session.outputs if o.name == data["crossing"]["output"]), None)
            if not output:  # never guess another monitor
                session.close()
                while not stored.changed() and os.path.exists(link.path):
                    time.sleep(CHECK_SECONDS)
                    break
                continue
            monitor = config.with_physical(output.describe(), data["crossing"])
            pixels, millimetres = config.along(data["crossing"]["edge"], monitor)
            layout = Layout(data, millimetres / pixels, monitor)
            edge = Edge(session)
            crossing = Crossing(edge, layout, link, data["speed"], data["push_px"],
                                lambda key: ctx.out.say(ctx.t(key)))
            if inbox:
                inbox.handler = lambda request, current=crossing: handle_text(current, request, ctx)
            edge.show(crossing, output, layout.surface())
            ctx.out.ok(ctx.t("crossing.ready"))
            ctx.out.row(ctx.t("crossing.monitor"), f"{output.name}  {output.width}x{output.height}")
            ctx.out.row(ctx.t("crossing.strip"),
                        ctx.t("crossing.strip_value", edge=ctx.t(f"edge.{layout.edge}"),
                              start=layout.start, end=layout.start + layout.length))
            ctx.out.row(ctx.t("crossing.back"), ctx.t("crossing.back_value"))
            crossing.run(stored.changed, inbox)
            session.close()
    finally:
        if inbox:
            inbox.close()


def monitors():
    session = Session()
    try:
        return session.monitors()
    finally:
        session.close()


def service_state():
    try:
        result = subprocess.run(["systemctl", "--user", "is-active", "crossing.service"],
                                capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() or "unknown"


def settings_page(ctx, path, job, find_monitors=monitors):
    """What the base page needs from this app: values, validation, state and actions."""

    def values():
        found = find_monitors()
        try:
            data = config.load(path)
            data = config.validate(data) if data is not None else config.default(found)
        except config.ConfigError:
            data = config.default(found)
        return data

    def save(data):
        sized = [config.with_physical(item, data.get("crossing", {}) if isinstance(data, dict) else {})
                 for item in find_monitors()]
        try:
            config.validate(data, sized)
        except config.ConfigError as problem:
            return ctx.t(str(problem), **problem.details)
        config.save(path, data)
        return None

    def state():
        drives = flash.find_drives()
        return {"monitors": find_monitors(), "service": service_state(),
                "flash": {"drive": flash.board_name(drives[0]) if len(drives) == 1 else None,
                          "drives": len(drives), "state": job.state, "done": job.done,
                          "total": len(flash.ORDER), "uncommitted": flash.uncommitted()}}

    def start(_body):
        started, key = job.start()
        return started, ctx.t(key)

    def send(body):
        if not isinstance(body, dict):
            return False, ctx.t("text.invalid")
        layout = body.get("layout", "us")
        try:
            normalized = text_input.normalize(body.get("text"))
            text_input.reports(normalized, layout)
        except text_input.TextError as problem:
            return False, ctx.t(str(problem), **problem.details)
        target = channel.socket_path()
        answer = channel.request(target, {"text": normalized, "layout": layout})
        if answer is None:
            return False, ctx.t("text.no_service")
        return answer

    return api.Page(declaration=ctx.paths.root / "ui.json", text=ctx.t, values=values, save=save,
                    revision=lambda: config.revision(path), state=state,
                    actions={"flash": start, "send": send})


def main(ctx: api.Context, argv: list[str]) -> int:
    port = argv[2] if len(argv) == 3 and argv[1] == "--port" else None
    if argv[:1] == ["serve"] and (len(argv) == 1 or port):
        action = lambda: serve(ctx, port)  # noqa: E731
    elif argv == ["settings"]:
        action = lambda: api.serve_page(ctx, settings_page(ctx, api.settings_file("crossing"), flash.Job()))  # noqa: E731
    else:
        ctx.out.err(ctx.t("crossing.usage"))
        return 0 if argv in ([], ["--help"], ["-h"]) else 2
    try:
        action()
    except KeyboardInterrupt:
        ctx.out.say()
    except (LinkError, WaylandError) as problem:
        ctx.out.error(ctx.t(str(problem), **getattr(problem, "details", {})))
        return 1
    return 0
