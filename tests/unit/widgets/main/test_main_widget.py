"""
Copyright (c) 2023 Proton AG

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
from proton.session.exceptions import ProtonAPIMissingScopeError

import gi
from gi.repository import Gtk

from proton.vpn.app.gtk.widgets.main.main_widget import MainWidget

from proton.vpn.app.gtk.widgets.main.notification_bar import NotificationBar
from proton.vpn.app.gtk.widgets.main.loading_widget import OverlayWidget
from tests.unit.testing_utils import process_gtk_events


def test_main_widget_initially_shows_login_widget_if_the_user_did_not_log_in_yet():
    controller_mock = Mock()
    controller_mock.user_logged_in = False
    controller_mock.get_settings.return_value.killswitch = 0
    main_window_mock = Mock()

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=main_window_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.initialize_visible_widget()

    assert main_widget.active_widget is main_widget.login_widget
    assert main_window_mock.header_bar.menu.logout_enabled is False


def test_main_widget_initially_shows_vpn_widget_if_the_user_had_already_logged_in():
    controller_mock = Mock()
    controller_mock.user_logged_in = True
    main_window_mock = Mock()

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=main_window_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.initialize_visible_widget()

    assert main_widget.active_widget is main_widget.vpn_widget
    assert main_window_mock.header_bar.menu.logout_enabled is True


def test_main_widget_switches_from_login_to_vpn_widget_after_login():
    main_window_mock = Mock()
    main_widget = MainWidget(
        controller=Mock(),
        main_window=main_window_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.active_widget = main_widget.login_widget

    main_widget.login_widget.emit("user-logged-in")

    assert main_widget.active_widget is main_widget.vpn_widget
    assert main_window_mock.header_bar.menu.logout_enabled is True


def test_main_widget_switches_from_vpn_to_login_widget_after_logout():
    main_window_mock = Mock()
    controller_mock = Mock()
    controller_mock.get_settings.return_value.killswitch = 0

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=main_window_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.vpn_widget = main_widget._create_vpn_widget()
    main_widget.active_widget = main_widget.vpn_widget

    logout_callback = main_window_mock.header_bar.menu.connect.call_args.args[1]
    logout_callback()

    assert main_widget.active_widget is main_widget.login_widget
    assert main_window_mock.header_bar.menu.logout_enabled is False


def test_main_widget_logs_an_unverified_sign_in_out_once_and_shows_login_widget():
    notifications_mock = Mock()
    notifications_mock.notification_bar = NotificationBar()
    controller_mock = Mock()
    controller_mock.get_settings.return_value.killswitch = 0
    logout = Future()
    controller_mock.logout.return_value = logout
    main_widget = MainWidget(
        controller=controller_mock,
        main_window=Mock(),
        notifications=notifications_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.vpn_widget = main_widget._create_vpn_widget()
    main_widget.active_widget = main_widget.vpn_widget

    # Every request of a held session fails, so the exception handler reports it more than once.
    main_widget.on_sign_in_not_verified()
    main_widget.on_sign_in_not_verified()
    controller_mock.logout.assert_called_once_with()
    assert main_widget.active_widget is main_widget.vpn_widget

    logout.set_result(None)
    process_gtk_events()

    assert main_widget.active_widget is main_widget.login_widget
    notifications_mock.show_error_dialog.assert_called_once_with(
        title=MainWidget.SIGN_IN_NOT_VERIFIED_TITLE,
        message=MainWidget.SIGN_IN_NOT_VERIFIED_MESSAGE
    )


def test_main_widget_switches_to_login_widget_and_shows_error_dialog_on_session_expired_error():
    main_window_mock = Mock()
    notifications_mock = Mock()
    notifications_mock.notification_bar = NotificationBar()
    controller_mock = Mock()
    controller_mock.get_settings.return_value.killswitch = 0

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=main_window_mock,
        notifications=notifications_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.vpn_widget = main_widget._create_vpn_widget()
    main_widget.active_widget = main_widget.vpn_widget
    main_widget.on_session_expired()

    assert main_widget.active_widget is main_widget.login_widget
    notifications_mock.show_error_dialog.assert_called_once_with(
        title=MainWidget.SESSION_EXPIRED_ERROR_TITLE,
        message=MainWidget.SESSION_EXPIRED_ERROR_MESSAGE
    )
    assert main_window_mock.header_bar.menu.logout_enabled is False


def test_main_widget_switches_to_login_widget_and_shows_error_message_on_app_version_not_supported():
    main_window_mock = Mock()
    notifications_mock = Mock()
    notifications_mock.notification_bar = NotificationBar()
    controller_mock = Mock()
    controller_mock.get_settings.return_value.killswitch = 0

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=main_window_mock,
        notifications=notifications_mock,
        overlay_widget=OverlayWidget()
    )
    main_widget.vpn_widget = main_widget._create_vpn_widget()
    main_widget.active_widget = main_widget.vpn_widget
    main_widget.on_app_version_not_supported("Update the app")

    assert main_widget.active_widget is main_widget.login_widget
    notifications_mock.show_error_message.assert_called_once_with("Update the app")
    notifications_mock.show_error_dialog.assert_not_called()
    main_window_mock.header_bar.menu.logout_button_click.assert_not_called()
    assert main_window_mock.header_bar.menu.logout_enabled is False


def test_run_start_actions_when_user_is_not_logged_in_and_start_the_app_with_login_widget():
    """This tests mainly the scenario where the user logs in for the first time
    and we ensure that after a successfull login, auto-connect is not triggered."""
    controller_mock = Mock()
    controller_mock.user_logged_in = False
    controller_mock.get_settings.return_value.killswitch = 0

    notifications_mock = Mock()
    notifications_mock.notification_bar = NotificationBar()

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=Mock(),
        overlay_widget=OverlayWidget(),
        notifications=notifications_mock
    )
    main_widget.initialize_visible_widget()

    main_widget.login_widget.emit("user-logged-in")

    main_widget.vpn_widget.emit("vpn-widget-ready")
    assert not controller_mock.run_startup_actions.called


def test_run_start_actions_when_user_is_logged_in_and_start_the_app_with_vpn_widget():
    controller_mock = Mock()
    controller_mock.user_logged_in = True

    notifications_mock = Mock()
    notifications_mock.notification_bar = NotificationBar()

    main_widget = MainWidget(
        controller=controller_mock,
        main_window=Mock(),
        overlay_widget=OverlayWidget(),
        notifications=notifications_mock
    )
    main_widget.initialize_visible_widget()
    main_widget.vpn_widget.emit("vpn-widget-ready")

    controller_mock.run_startup_actions.assert_called_once()

def test_main_widget_shows_error_modal_when_startup_compatibility_check_returns_false():
    controller_mock = Mock()
    controller_mock.passes_startup_checks.return_value = False
    notifications_mock = Mock()
    notifications_mock.notification_bar = NotificationBar()
    main_widget = MainWidget(
        controller=controller_mock,
        main_window=Mock(),
        overlay_widget=OverlayWidget(),
        notifications=notifications_mock
    )
    main_widget.initialize_visible_widget()

    notifications_mock.show_error_dialog.assert_called_once_with(
        MainWidget.INCOMPATIBILITY_ERROR_MESSAGE,
        None
    )

