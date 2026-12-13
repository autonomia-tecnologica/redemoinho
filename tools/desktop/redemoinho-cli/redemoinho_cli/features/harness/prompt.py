"""Step-by-step text UI of the installer."""
import os
import re
import sys

from redemoinho_cli.base import colors
from redemoinho_cli.base.i18n import t
from redemoinho_cli.features.harness import common


# --- text UI -----------------------------------------------------------------------------------

class UI:
    def __init__(self, stdin=None, stdout=None, stderr=None):
        self.inp = stdin or sys.stdin
        self.out = stdout or sys.stdout
        self.err = stderr or sys.stderr
        self.color = bool(getattr(self.out, "isatty", lambda: False)()) and not os.environ.get("NO_COLOR")

    def _style(self, text, code):
        return f"{code}{text}{colors.R}" if self.color else text

    def line(self, text=""):
        self.out.write(text + "\n")
        self.out.flush()

    def section(self, text):
        self.line()
        self.line(self._style(f"=== {text} ===", colors.B + colors.BLUE))

    def ok(self, text):
        self.line(self._style(t("installer.status.ok"), colors.GREEN) + text)

    def warn(self, text):
        self.line(self._style(t("installer.status.warn"), colors.YELLOW) + text)

    def error(self, text):
        self.err.write(self._style(t("installer.status.error"), colors.RED) + text + "\n")
        self.err.flush()

    def _answer(self):
        """One line from stdin; EOF aborts the step (nothing is done without an answer)."""
        self.out.flush()
        answer = self.inp.readline()
        if answer == "":
            self.line(t("installer.abort.no_answer"))
            raise common.Aborted()
        return answer.strip()

    def confirm(self, key, **kw):
        """Explicit confirmation; EOF and any answer not listed as yes abort the step."""
        self.out.write(t(key, **kw) + t("installer.answer.hint"))
        if self._answer().lower() not in t("installer.answer.yes").split():
            self.line(t("installer.abort.declined"))
            raise common.Aborted()

    def yes_no(self, key, **kw):
        """A yes/no choice where "no" is a valid answer, not an abort (item 93 management)."""
        self.out.write(t(key, **kw) + t("installer.answer.hint"))
        return self._answer().lower() in t("installer.answer.yes").split()

    def providers(self, key):
        """Mark provider names from PROVIDERS, by number or exact name; empty means none.

        The answer is returned in canonical order, so the first marked profile is stable."""
        options = "\n".join(f"  {index}. {name}" for index, name in enumerate(common.PROVIDERS, 1))
        self.out.write(t(key, options=options) + t("installer.answer.text_hint"))
        chosen = set()
        for token in re.split(r"[\s,]+", self._answer().lower()):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(common.PROVIDERS):
                chosen.add(common.PROVIDERS[int(token) - 1])
            elif token in common.PROVIDERS:
                chosen.add(token)
            else:
                self.error(t("installer.providers.invalid", option=token, count=len(common.PROVIDERS)))
                raise common.Aborted()
        return [name for name in common.PROVIDERS if name in chosen]

    def default_profile(self, key, names):
        """Choose the default profile among the marked ones; an empty answer keeps the first."""
        options = "\n".join(f"  {index}. {name}" for index, name in enumerate(names, 1))
        self.out.write(t(key, options=options, default=names[0]) + t("installer.answer.text_hint"))
        answer = self._answer()
        if not answer:
            return names[0]
        token = answer.split()[0].lower()
        if token.isdigit() and 1 <= int(token) <= len(names):
            return names[int(token) - 1]
        if token in names:
            return token
        self.error(t("installer.default.invalid", option=token, count=len(names)))
        raise common.Aborted()
