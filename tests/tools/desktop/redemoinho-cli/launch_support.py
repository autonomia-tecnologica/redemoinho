"""The launch line of a profile, printed by a child process with the caller's environment.

The CLI no longer has a `command` subcommand (the session tool is not wrapped any more); the adapters
still build the launch line, and these tests keep covering it through the same code path.
"""
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).resolve().parents[4] / "tools" / "desktop" / "redemoinho-cli"

CODE = """
import sys
sys.path.insert(0, sys.argv[1])
from redemoinho_cli.core import agents
from redemoinho_cli.core.config import profiles, store
from redemoinho_cli.core.config import settings
name = sys.argv[2] or profiles.default_profile()
try:
    settings.validate_command(profiles.profile_command(name), name)
    print(agents.adapter_for(name).launch(name))
except store.SettingsError as error:
    print(error, file=sys.stderr)
    sys.exit(2)
"""


def run_launch(env, profile=""):
    return subprocess.run([sys.executable, "-c", CODE, str(CLI), profile], env=env,
                          capture_output=True, text=True, check=False, timeout=60)
