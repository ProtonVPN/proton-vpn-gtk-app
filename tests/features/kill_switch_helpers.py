"""Helpers for the kill switch scenarios.

The kill switch is machine-wide: once a user turns it on, only that user or root can change it. "Another user" is root
here (uid 0), through passwordless sudo: run these scenarios on a test VM, never on your workstation.

The app and api-core are imported as installed, or from PYTHONPATH (a branch's checkout).
On a leased machine (gui_helpers.machine) the commands, the password prompt's keyboard and the test session app are
the machine's.
"""
import subprocess
from pathlib import Path

from gui_helpers import on_machine

KILL_SWITCH = ["me.proton.vpn.kill_switch", "/me/proton/vpn/kill_switch", "me.proton.vpn.kill_switch"]
OWNER_FILE = "/var/lib/Proton/VPN/firewall-kill-switch.json"
# The polkit action's message, shown by the desktop's password prompt (api-core's
# me.proton.vpn.kill-switch.disable.policy).
PASSWORD_PROMPT_MESSAGE = "Authentication is required to turn off the Proton VPN kill switch"
TEST_SESSION_APP = Path(__file__).resolve().parent / "fake_session_app.py"


def run(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """Run a command (no shell), its output captured."""
    result = on_machine("subprocess").run(args, capture_output=True, text=True, check=False)
    if check and result.returncode:
        raise RuntimeError(f"{args!r} failed ({result.returncode}): {result.stdout}{result.stderr}")
    return result


def as_root(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return run(["sudo", "-n", *args], check)


def turn_on_kill_switch_as_root() -> None:
    """Another user (root) turns on the kill switch: it blocks all traffic but the LAN."""
    as_root(["busctl", "call", *KILL_SWITCH, "Enable", "(ussb)", "0", "", "", "false"])


def turn_off_kill_switch_as_root() -> None:
    """Turns off the kill switch and IPv6 leak protection, whoever owns them."""
    as_root(["busctl", "call", *KILL_SWITCH, "Disable"], check=False)
    as_root(["busctl", "call", *KILL_SWITCH, "DisableIpv6LeakProtection"], check=False)


def owner_uid() -> int | None:
    """The uid recorded as the kill switch's owner, None if nobody owns it."""
    result = as_root(["cat", OWNER_FILE], check=False)
    if result.returncode:
        return None
    return int(result.stdout.split(":")[1].strip(" }\n"))


def kill_switch_tables() -> list[str]:
    """The Proton VPN nftables tables installed."""
    return [line for line in as_root(["nft", "list", "tables"]).stdout.splitlines() if "proton" in line]


class MutterKeyboard:
    """Real keyboard input on Wayland, through Mutter's remote-desktop D-Bus interface (what GNOME's remote desktop
    uses): keys go to whatever has the keyboard focus, e.g. GNOME Shell's password prompt. Needs the desktop session's
    D-Bus; the session lasts as long as this object's D-Bus connection."""
    BUS_NAME = "org.gnome.Mutter.RemoteDesktop"
    SESSION_INTERFACE = "org.gnome.Mutter.RemoteDesktop.Session"
    ESCAPE, RETURN = 0xff1b, 0xff0d  # X keysyms

    def __init__(self):
        self._gio, self._glib = on_machine("gi.repository.Gio"), on_machine("gi.repository.GLib")
        self._bus = self._gio.bus_get_sync(self._gio.BusType.SESSION)
        self._session = self._call("/org/gnome/Mutter/RemoteDesktop", self.BUS_NAME, "CreateSession", reply="(o)")[0]
        self._call(self._session, self.SESSION_INTERFACE, "Start")

    def _call(self, path, interface, method, args=None, reply=None):
        return self._bus.call_sync(self.BUS_NAME, path, interface, method, args,
                                   self._glib.VariantType(reply) if reply else None,
                                   self._gio.DBusCallFlags.NONE, -1, None)

    def press(self, keysym: int) -> None:
        for pressed in (True, False):
            self._call(self._session, self.SESSION_INTERFACE, "NotifyKeyboardKeysym",
                       self._glib.Variant("(ub)", (keysym, pressed)))

    def type(self, text: str) -> None:
        for character in text:
            self.press(ord(character))  # Latin-1 characters' keysyms are their code points

    def close(self) -> None:
        self._call(self._session, self.SESSION_INTERFACE, "Stop")
