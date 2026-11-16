"""Helpers the steps and hooks share: start Proton VPN, find and act on its widgets over AT-SPI (dogtail), read the test
accounts.

The app runs in the C locale, so a widget's name is the English string of the app's source (proton/vpn/app/gtk/).
dogtail.tree is imported inside the functions: at import time it binds to the accessibility bus.
"""

import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep

APP_COMMAND = "protonvpn-app"
LOG_PATH = Path("results/protonvpn-app.log")
# gettext returns the untranslated (English) strings in the C locale: the widget names.
ENGLISH = {"LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"}
TIMEOUT = 60

BUTTON_ROLES = {"button", "push button", "toggle button"}
TEXT_ROLES = {"text", "entry", "password text"}
WINDOW_ROLES = {"frame", "window", "dialog"}
# The headerbar menu's items and the main window actions they activate (widgets/headerbar/menu/menu.py): the menu's
# popover only opens on a real click, the main window lists these actions instead.
MENU_ACTIONS = {"Settings": "win.settings", "Sign out": "win.logout", "Quit": "win.quit"}
# What libatspi raises when the app answers after its timeout: the app still does the action.
NO_REPLY = "Did not receive a reply"


def wait_until(condition: Callable[[], object], timeout: float = TIMEOUT) -> bool:
    """Poll condition() until it is true; False if it still is not after timeout seconds."""
    deadline = monotonic() + timeout
    while not condition():
        if monotonic() > deadline:
            return False
        sleep(0.5)
    return True


def start_app() -> subprocess.Popen:
    """Start Proton VPN, its output in LOG_PATH. A Proton VPN already running is closed first."""
    subprocess.run(["pkill", "-x", APP_COMMAND], check=False)
    wait_until(lambda: subprocess.run(["pgrep", "-x", APP_COMMAND], capture_output=True, check=False).returncode)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("wb") as log:
        return subprocess.Popen([APP_COMMAND], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True, env={**os.environ, **ENGLISH})


def stop_app(process: subprocess.Popen) -> None:
    """Close Proton VPN, kill it if it does not exit within 10 s."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def get_application(process: subprocess.Popen):
    """Return Proton VPN's node in the accessibility tree, fail at once if the app exits before it shows."""
    from dogtail.tree import root

    own_name = Path(sys.argv[0]).name
    deadline = monotonic() + TIMEOUT
    while monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{APP_COMMAND} exited with code {process.returncode}, see {LOG_PATH}")
        for application in root.applications():
            if "proton" in application.name.lower() and application.name != own_name:
                return application
        sleep(1)
    raise RuntimeError(f"Proton VPN not in the accessibility tree within {TIMEOUT} s, see {LOG_PATH}")


def find_node(parent, predicate: Callable[[object], bool]):
    """Return the first descendant of parent matching predicate right now, None if there is none."""
    return parent.find_child(predicate, retry=False, require_result=False)


def wait_for_node(parent, predicate: Callable[[object], bool], timeout: float = TIMEOUT):
    """Return the first descendant of parent matching predicate once there is one, None after timeout."""
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if (node := find_node(parent, predicate)) is not None:
            return node
        sleep(0.5)
    return None


def is_shown(application, text: str) -> bool:
    """Tell whether a widget called text shows right now: a label, a banner, a button."""
    return find_node(application, lambda x: x.name == text and x.showing) is not None


def placeholder(node) -> str:
    """Return the grey hint text of a text field (GTK 4 exposes it as the placeholder-text attribute), "" if none."""
    try:
        return (node.get_attributes() or {}).get("placeholder-text", "")
    except Exception:  # noqa: BLE001 a node without attributes
        return ""


def act(node, action: str) -> None:
    """Do a node's named action ("click", "activate"...) over AT-SPI."""
    from dogtail.accessibles.accessible_actions import ActionNotSupported
    from gi.repository import GLib

    try:
        node.do_action_named(action)
    except (ActionNotSupported, GLib.Error) as error:
        if NO_REPLY not in str(error):
            raise


def click_on(parent, name: str, timeout: float = TIMEOUT) -> None:
    """Click on the showing widget called name (a button), through its first action: no pointer needed."""
    node = wait_for_node(parent, lambda x: x.name == name and x.showing and list(x.actions), timeout)
    assert node is not None, f"Nothing called {name!r} to click on within {timeout} s"
    act(node, next(iter(node.actions)))


def text_field(application, field: str):
    """Return the showing text field called field, by its name or its placeholder ("Username", "Password"). GTK
    without the placeholder attribute: "Password" is the password field, anything else the first text field."""
    fields = application.find_children(lambda x: x.role_name in TEXT_ROLES and x.showing)
    for node in fields:
        if field in (node.name, placeholder(node)):
            return node
    password_fields = [node for node in fields if node.role_name == "password text"]
    other_fields = [node for node in fields if node.role_name != "password text"]
    candidates = password_fields if field.lower() == "password" else other_fields
    assert candidates, f"No {field!r} field showing"
    return candidates[0]


def input_text(application, field: str, text: str) -> None:
    """Type text in the field called field (text_field), replacing what it holds."""
    node = text_field(application, field)
    node.text = text
    # A password field does not expose its text, there is nothing to check.
    if node.role_name != "password text":
        assert wait_until(lambda: node.text == text, 5), f"{field!r} shows {node.text!r}, not {text!r}"


def window(application, title: str, timeout: float = TIMEOUT):
    """Return the window or dialog called title once it shows, None after timeout."""
    return wait_for_node(application, lambda x: x.role_name in WINDOW_ROLES and x.name == title and x.showing, timeout)


def select_from_menu(application, item: str) -> None:
    """Do what the headerbar menu's item does, through its main window action (MENU_ACTIONS)."""
    main_window = window(application, "Proton VPN")
    assert main_window is not None, "No 'Proton VPN' main window"
    action = MENU_ACTIONS[item]
    assert wait_until(lambda: action in main_window.actions, 10), (
        f"No {action} for {item!r}: {list(main_window.actions)}"
    )
    act(main_window, action)


def is_signed_in(application) -> bool:
    """The main window shows: its Connect or Disconnect button (widgets/vpn/quick_connect_widget.py)."""
    return find_node(application, lambda x: x.name in {"Connect", "Disconnect", "Cancel Connection"}
                     and x.role_name in BUTTON_ROLES and x.showing) is not None


def is_signed_out(application) -> bool:
    """The sign-in form shows: its password field (widgets/login/login_form.py)."""
    return find_node(application, lambda x: x.role_name == "password text" and x.showing) is not None


def wait_for_start_screen(application) -> bool:
    """Wait for the main window (True, signed in) or the sign-in form (False)."""
    assert wait_until(lambda: is_signed_in(application) or is_signed_out(application)), (
        f"Neither the main window nor the sign-in form within {TIMEOUT} s"
    )
    return is_signed_in(application)


def sign_in(application, username: str, password: str) -> None:
    input_text(application, "Username", username)
    input_text(application, "Password", password)
    click_on(application, "Sign in")
    assert wait_until(lambda: is_signed_in(application)), f"Not signed in as {username} within {TIMEOUT} s"


def sign_out(application) -> None:
    select_from_menu(application, "Sign out")
    assert wait_until(lambda: is_signed_out(application), 30), "No sign-in form within 30 s of signing out"


@dataclass(frozen=True)
class TestAccount:
    user: str
    username: str
    password: str


def get_test_account(user: str) -> TestAccount | None:
    """Return the test account of user (free_user, plus_user...) from <USER>_USERNAME and <USER>_PASSWORD
    (FREE_USER_USERNAME...), None if either is not set."""
    username = os.getenv(f"{user.upper()}_USERNAME")
    password = os.getenv(f"{user.upper()}_PASSWORD")
    if not username or not password:
        return None
    return TestAccount(user, username, password)
