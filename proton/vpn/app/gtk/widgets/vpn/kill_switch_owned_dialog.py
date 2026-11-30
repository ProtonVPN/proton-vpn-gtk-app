"""
Dialog shown when another user's kill switch blocks the connection.


Copyright (c) 2026 Proton AG

This file is part of Proton VPN.

Proton VPN is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Proton VPN is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with ProtonVPN.  If not, see <https://www.gnu.org/licenses/>.
"""
from concurrent.futures import Future
from typing import Optional

from proton.vpn import logging
from proton.vpn.connection import states
from proton.vpn.killswitch.disabler import DisableOutcome

from proton.vpn.app.gtk import Gtk
from proton.vpn.app.gtk.controller import Controller
from proton.vpn.app.gtk.translator import C_
from proton.vpn.app.gtk.utils.glib import run_once
from proton.vpn.app.gtk.utils.safe_signal_connect import safe_signal_connect
from proton.vpn.app.gtk.widgets.main.notifications import (
    DialogButton, build_error_dialog, set_dialog_message
)

logger = logging.getLogger(__name__)

DISCONNECT_RESPONSE = Gtk.ResponseType.CANCEL
TURN_OFF_RESPONSE = Gtk.ResponseType.ACCEPT


class KillSwitchOwnedDialog:
    """
    Asks the user what to do when the connection failed because another user on this
    computer turned on the kill switch (only they or root can change it):

    - disconnect, leaving the other user's kill switch on;
    - turn it off as root (asks for an administrator password) and connect again.

    If turning it off doesn't succeed, the dialog stays open showing why, so that the
    user can try again or disconnect.
    """
    TITLE = C_("title", "Kill switch turned on by another user")
    MESSAGE = C_(
        "error",
        "Another user on this computer turned on the Proton VPN kill switch, "
        "and it's blocking your connection. Only an administrator can turn it off."
    )
    HINT = C_(
        "error",
        "Turning it off will ask for an administrator password. "
        "If you disconnect instead, the kill switch stays on and may keep "
        "blocking your internet access."
    )
    WAITING_HINT = C_("message", "Waiting for authentication...")
    NOT_AUTHORIZED_HINT = C_(
        "error",
        "The kill switch is still on: authentication was cancelled or failed. "
        "Try again or disconnect."
    )
    FAILED_HINT = C_(
        "error",
        "Couldn't turn off the kill switch. Try again or disconnect."
    )

    def __init__(self, controller: Controller):
        self._controller = controller
        self._dialog: Optional[Gtk.MessageDialog] = None
        self._turning_off = False

    @property
    def dialog(self) -> Optional[Gtk.MessageDialog]:
        """The dialog, while it's open."""
        return self._dialog

    def show(self, parent: Optional[Gtk.Window]):
        """Shows the dialog. If it's already open, brings it to the front instead."""
        if self._dialog:
            self._dialog.present()
            return

        logger.info("Kill switch owned by another user: asking the user what to do.")
        self._dialog = build_error_dialog(
            parent, self.TITLE, self.MESSAGE, self.HINT,
            buttons=[
                DialogButton(C_("button", "Disconnect"), DISCONNECT_RESPONSE),
                DialogButton(C_("button", "Turn off kill switch"), TURN_OFF_RESPONSE),
            ]
        )
        self._dialog.set_default_response(TURN_OFF_RESPONSE)
        safe_signal_connect(self._dialog, "response", self._on_response)
        safe_signal_connect(self._dialog, "close-request", self._on_close_request)
        self._dialog.present()

    def close(self):
        """Closes the dialog, if open."""
        if not self._dialog:
            return

        self._dialog.destroy()
        self._dialog = None

    def _on_close_request(self, _dialog: Gtk.MessageDialog) -> bool:
        # The dialog can't be closed while waiting for the result: the user is answering
        # the authentication dialog, and the result decides whether to connect again.
        return self._turning_off

    def _on_response(self, dialog: Gtk.MessageDialog, response_id: int):
        if dialog is not self._dialog or self._turning_off:
            return

        if response_id == DISCONNECT_RESPONSE:
            logger.info("Kill switch owned by another user: the user chose to disconnect.")
            self.close()
            self._controller.disconnect()
        elif response_id == TURN_OFF_RESPONSE:
            logger.info("Kill switch owned by another user: the user chose to turn it off.")
            self._turn_off_kill_switch()
        else:
            # Closed (e.g. Esc): nothing changes, the connection stays in the error state.
            logger.info("Kill switch owned by another user: the user closed the dialog.")
            self.close()

    def _turn_off_kill_switch(self):
        self._set_turning_off(True)
        set_dialog_message(self._dialog, self.MESSAGE, self.WAITING_HINT)
        self._controller.turn_off_kill_switch_as_admin().add_done_callback(self._on_disable_done)

    def _on_disable_done(self, future: Future):
        # Called from the executor's thread.
        try:
            outcome = future.result()
        except Exception:  # pylint: disable=broad-except
            # The disabler doesn't raise, but a cancelled future would.
            logger.exception("Couldn't turn off the kill switch.")
            outcome = DisableOutcome.FAILED
        run_once(self._on_kill_switch_disable_outcome, outcome)

    def _on_kill_switch_disable_outcome(self, outcome: DisableOutcome):
        self._set_turning_off(False)

        if outcome == DisableOutcome.DISABLED:
            self.close()
            self._connect_again()
            return

        if not self._dialog:
            # Closed meanwhile because the connection left the error state.
            return

        hint = (
            self.NOT_AUTHORIZED_HINT if outcome == DisableOutcome.NOT_AUTHORIZED
            else self.FAILED_HINT
        )
        set_dialog_message(self._dialog, self.MESSAGE, hint)

    def _connect_again(self):
        if not isinstance(self._controller.current_connection_status, states.Error):
            # The user did something else meanwhile (e.g. disconnected).
            return

        if not self._controller.reconnect():
            # The server is gone, so end in the disconnected state.
            self._controller.disconnect()

    def _set_turning_off(self, turning_off: bool):
        self._turning_off = turning_off
        if self._dialog:
            self._dialog.set_response_sensitive(DISCONNECT_RESPONSE, not turning_off)
            self._dialog.set_response_sensitive(TURN_OFF_RESPONSE, not turning_off)
