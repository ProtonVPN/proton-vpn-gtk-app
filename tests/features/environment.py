"""behave hooks: read tests/features/.env, skip @skip scenarios (and all of them without a desktop), close Proton
VPN after each scenario, undo the kill switch scenarios' changes, sign out at the end if a scenario opened the app."""

import os
import sys
from pathlib import Path

from gui_helpers import (
    get_application,
    sign_out,
    start_app,
    stop_app,
    wait_for_start_screen,
)
from kill_switch_helpers import turn_off_kill_switch_as_root

ENV_FILE = Path(__file__).resolve().parent / ".env"


def load_env_file(path: Path) -> None:
    """KEY=VALUE lines into os.environ, a variable already set wins. Blank lines, # comments and a missing file are
    skipped, quotes around a value dropped."""
    if not path.exists():
        return
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.removeprefix("export ").split("=", 1))
        if len(value) > 1 and value[0] in "'\"" and value[-1] == value[0]:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def apply_pythonpath() -> None:
    """PYTHONPATH from .env (e.g. a branch's checkout, to test its code instead of the installed one): first on
    sys.path for the steps, and in the environment for the programs they start."""
    for path in reversed([p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]):
        path = str(Path(path).expanduser().resolve())
        if path not in sys.path:
            sys.path.insert(0, path)


def apply_dont_write_bytecode() -> None:
    """PYTHONDONTWRITEBYTECODE from .env (no __pycache__ in the checkouts on PYTHONPATH): Python reads it only at
    startup, so it's applied to this process here; the programs the steps start get it from the environment."""
    if os.environ.get("PYTHONDONTWRITEBYTECODE"):
        sys.dont_write_bytecode = True


def before_all(context):
    load_env_file(ENV_FILE)
    apply_pythonpath()
    apply_dont_write_bytecode()


def has_display() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))


def before_scenario(context, scenario):
    context.app_process = None
    context.kill_switch_touched = False
    tags = scenario.effective_tags
    if "skip" in tags:
        scenario.skip("tagged @skip")
    elif not has_display():
        scenario.skip("the app needs a desktop session: no WAYLAND_DISPLAY or DISPLAY")


def after_scenario(context, scenario):
    if context.app_process is not None:
        stop_app(context.app_process)
    if context.kill_switch_touched:
        turn_off_kill_switch_as_root()


def after_all(context):
    if not context.config.userdata.get("app_opened"):
        return  # No scenario opened Proton VPN, so none signed in.
    process = start_app()
    try:
        application = get_application(process)
        if wait_for_start_screen(application):
            sign_out(application)
    finally:
        stop_app(process)
