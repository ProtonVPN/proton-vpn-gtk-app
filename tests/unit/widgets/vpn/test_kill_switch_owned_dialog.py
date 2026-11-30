"""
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
from unittest.mock import Mock

import pytest

from proton.vpn.connection import states

from proton.vpn.app.gtk import Gtk
from proton.vpn.killswitch.disabler import DisableOutcome
from proton.vpn.app.gtk.widgets.vpn.kill_switch_owned_dialog import (
    KillSwitchOwnedDialog, DISCONNECT_RESPONSE, TURN_OFF_RESPONSE
)
from tests.unit.testing_utils import process_gtk_events


class FakeDisabler:
    """Stands in for Controller.turn_off_kill_switch_as_admin: returns a future that the
    test resolves when it wants."""
    def __init__(self):
        self.futures = []

    def disable(self) -> Future:
        future = Future()
        self.futures.append(future)
        return future

    def finish(self, outcome: DisableOutcome):
        self.futures[-1].set_result(outcome)
        process_gtk_events()


@pytest.fixture
def disabler():
    return FakeDisabler()


@pytest.fixture
def controller(disabler):
    controller = Mock()
    controller.current_connection_status = states.Error()
    controller.reconnect.return_value = True
    controller.turn_off_kill_switch_as_admin.side_effect = disabler.disable
    return controller


@pytest.fixture
def ks_dialog(controller):
    ks_dialog = KillSwitchOwnedDialog(controller)
    ks_dialog.show(parent=None)
    yield ks_dialog
    ks_dialog.close()


def secondary_text(ks_dialog) -> str:
    return ks_dialog.dialog.props.secondary_text


def test_show_opens_a_dialog_saying_an_administrator_password_will_be_asked(ks_dialog):
    assert ks_dialog.dialog is not None
    assert ks_dialog.dialog.props.text == KillSwitchOwnedDialog.TITLE
    assert "administrator password" in secondary_text(ks_dialog)


def test_show_again_reuses_the_open_dialog(ks_dialog):
    dialog = ks_dialog.dialog

    ks_dialog.show(parent=None)

    assert ks_dialog.dialog is dialog


def test_disconnect_closes_the_dialog_and_disconnects(ks_dialog, controller, disabler):
    ks_dialog.dialog.response(DISCONNECT_RESPONSE)

    assert ks_dialog.dialog is None
    controller.disconnect.assert_called_once()
    assert disabler.futures == []


def test_closing_the_dialog_changes_nothing(ks_dialog, controller, disabler):
    ks_dialog.dialog.close()

    assert ks_dialog.dialog is None
    controller.disconnect.assert_not_called()
    controller.reconnect.assert_not_called()
    assert disabler.futures == []


def test_turn_off_waits_for_authentication_without_letting_the_user_close_the_dialog(
        ks_dialog, controller, disabler
):
    ks_dialog.dialog.response(TURN_OFF_RESPONSE)

    assert len(disabler.futures) == 1
    assert KillSwitchOwnedDialog.WAITING_HINT in secondary_text(ks_dialog)

    # Any other response or close request is ignored while waiting.
    ks_dialog.dialog.response(DISCONNECT_RESPONSE)
    ks_dialog.dialog.close()
    assert ks_dialog.dialog is not None
    controller.disconnect.assert_not_called()


def test_turn_off_closes_the_dialog_and_reconnects_when_the_kill_switch_was_turned_off(
        ks_dialog, controller, disabler
):
    ks_dialog.dialog.response(TURN_OFF_RESPONSE)
    disabler.finish(DisableOutcome.DISABLED)

    assert ks_dialog.dialog is None
    controller.reconnect.assert_called_once()
    controller.disconnect.assert_not_called()


def test_turn_off_disconnects_when_reconnecting_is_not_possible(ks_dialog, controller, disabler):
    controller.reconnect.return_value = False  # E.g. the server is no longer in the list.

    ks_dialog.dialog.response(TURN_OFF_RESPONSE)
    disabler.finish(DisableOutcome.DISABLED)

    controller.disconnect.assert_called_once()


def test_turn_off_does_not_reconnect_when_the_connection_left_the_error_state_meanwhile(
        ks_dialog, controller, disabler
):
    ks_dialog.dialog.response(TURN_OFF_RESPONSE)
    controller.current_connection_status = states.Disconnected()
    ks_dialog.close()

    disabler.finish(DisableOutcome.DISABLED)

    controller.reconnect.assert_not_called()
    controller.disconnect.assert_not_called()


@pytest.mark.parametrize("outcome, expected_hint", [
    (DisableOutcome.NOT_AUTHORIZED, KillSwitchOwnedDialog.NOT_AUTHORIZED_HINT),
    (DisableOutcome.FAILED, KillSwitchOwnedDialog.FAILED_HINT),
])
def test_turn_off_keeps_the_dialog_open_showing_why_when_the_kill_switch_is_still_on(
        ks_dialog, controller, disabler, outcome, expected_hint
):
    ks_dialog.dialog.response(TURN_OFF_RESPONSE)
    disabler.finish(outcome)

    assert ks_dialog.dialog is not None
    assert expected_hint in secondary_text(ks_dialog)
    controller.reconnect.assert_not_called()
    controller.disconnect.assert_not_called()


def test_turn_off_can_be_retried_after_failing(ks_dialog, controller, disabler):
    ks_dialog.dialog.response(TURN_OFF_RESPONSE)
    disabler.finish(DisableOutcome.NOT_AUTHORIZED)

    ks_dialog.dialog.response(TURN_OFF_RESPONSE)
    disabler.finish(DisableOutcome.DISABLED)

    assert len(disabler.futures) == 2
    controller.reconnect.assert_called_once()


def test_close_closes_the_dialog(ks_dialog):
    ks_dialog.close()

    assert ks_dialog.dialog is None


def test_dialog_has_disconnect_and_turn_off_buttons(ks_dialog):
    labels = []
    child = ks_dialog.dialog.get_widget_for_response(DISCONNECT_RESPONSE)
    labels.append(child.get_label())
    child = ks_dialog.dialog.get_widget_for_response(TURN_OFF_RESPONSE)
    labels.append(child.get_label())

    assert labels == ["Disconnect", "Turn off kill switch"]
    assert isinstance(ks_dialog.dialog, Gtk.MessageDialog)
