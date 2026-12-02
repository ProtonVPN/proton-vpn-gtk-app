"""behave hooks: read tests/features/.env, skip @skip scenarios (and all of them without a desktop), close Proton
VPN after each scenario, undo the kill switch scenarios' changes, sign out at the end if a scenario opened the app.
With a machines plugin installed (entry point group behave.machines, e.g. gluon): each scenario on a machine it
leases into context.vm, reset after it, the app driven there through gluon's GUI bridge (gui_helpers.machine)."""

import os
import sys
from importlib.metadata import entry_points
from pathlib import Path

import gui_helpers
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


def load_machines_plugin():
    """The installed machines plugin, None if there is none.

    A plugin's package declares a module in the behave.machines entry point group, e.g. gluon's pyproject.toml:
    [project.entry-points."behave.machines"] gluon = "gluon.behave". Installing the package registers that module, and
    its functions (before_all, before_scenario, before_step) are behave hooks this file calls.
    """
    return next((ep.load() for ep in entry_points(group="behave.machines")), None)


def before_all(context):
    load_env_file(ENV_FILE)
    apply_pythonpath()
    apply_dont_write_bytecode()
    context.machines = load_machines_plugin()
    if context.machines:
        context.machines.before_all(context)


def has_display() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))


def before_scenario(context, scenario):
    context.app_process = None
    context.kill_switch_touched = False
    if "skip" in scenario.effective_tags:
        scenario.skip("tagged @skip")
        return
    if context.machines:
        context.machines.before_scenario(context, scenario)
    if vm := getattr(context, "vm", None):
        from gluon import bridge  # pylint: disable=import-outside-toplevel  a leased machine is gluon's

        gui_helpers.machine = bridge.connect(vm)
    elif not has_display():
        scenario.skip("the app needs a desktop session: no WAYLAND_DISPLAY or DISPLAY")


def before_step(context, step):
    if context.machines:
        context.machines.before_step(context, step)


def after_scenario(context, scenario):
    try:
        if context.app_process is not None:
            gui_helpers.stop_app(context.app_process)
            if vm := getattr(context, "vm", None):
                vm.get(gui_helpers.MACHINE_LOG_PATH, gui_helpers.LOG_PATH)
        if context.kill_switch_touched:
            turn_off_kill_switch_as_root()
    finally:
        if gui_helpers.machine is not None:
            gui_helpers.machine.close()
            gui_helpers.machine = None


def after_all(context):
    if context.machines is not None:  # a plugin's machines are reset when given back
        return
    if not context.config.userdata.get("app_opened"):
        return  # No scenario opened Proton VPN, so none signed in.
    process = gui_helpers.start_app()
    try:
        application = gui_helpers.get_application(process)
        if gui_helpers.wait_for_start_screen(application):
            gui_helpers.sign_out(application)
    finally:
        gui_helpers.stop_app(process)
