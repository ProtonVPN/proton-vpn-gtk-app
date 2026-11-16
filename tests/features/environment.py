"""behave hooks: read tests/features/.env, skip @skip scenarios, close Proton VPN after each scenario, sign out at the
end."""

import os
from pathlib import Path

from gui_helpers import (
    get_application,
    sign_out,
    start_app,
    stop_app,
    wait_for_start_screen,
)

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


def before_all(context):
    load_env_file(ENV_FILE)


def before_scenario(context, scenario):
    context.app_process = None
    if "skip" in scenario.effective_tags:
        scenario.skip("tagged @skip")


def after_scenario(context, scenario):
    if context.app_process is not None:
        stop_app(context.app_process)


def after_all(context):
    process = start_app()
    try:
        application = get_application(process)
        if wait_for_start_screen(application):
            sign_out(application)
    finally:
        stop_app(process)
