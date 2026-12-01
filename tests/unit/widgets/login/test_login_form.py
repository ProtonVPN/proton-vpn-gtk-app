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

import pytest
from proton.vpn.session.dataclasses import LoginResult
from proton.vpn.session.human_verification import BrowserHumanVerification

from proton.vpn.app.gtk import Gtk
from proton.vpn.app.gtk.widgets.login.human_verification_dialog import HumanVerificationDialog
from proton.vpn.app.gtk.widgets.login.login_form import LoginForm
from tests.unit.testing_utils import process_gtk_events


@pytest.fixture
def controller_mocking_successful_login():
    controller_mock = Mock()

    login_result_future = Future()
    login_result_future.set_result(
        LoginResult(success=True, authenticated=True, twofa_required=False)
    )
    controller_mock.login.return_value = login_result_future

    return controller_mock


def test_login_form_signals_when_the_user_is_authenticated(
        controller_mocking_successful_login
):
    login_form = LoginForm(
        controller=controller_mocking_successful_login,
        notifications=Mock(),
        overlay_widget=Mock()
    )
    user_logged_in_callback = Mock()
    login_form.connect("user-authenticated", user_logged_in_callback)

    login_form.username = "username"
    login_form.password = "password"
    login_form.submit_login()

    process_gtk_events()

    controller_mocking_successful_login.login.assert_called_once_with(
        "username", "password", human_verification=None
    )
    two_factor_auth_required = False
    user_logged_in_callback.assert_called_once_with(
        login_form, two_factor_auth_required
    )


def test_login_form_authenticates_user_when_pressing_enter_on_username_field(
        controller_mocking_successful_login
):
    login_form = LoginForm(
        controller=controller_mocking_successful_login,
        notifications=Mock(),
        overlay_widget=Mock()
    )
    user_logged_in_callback = Mock()
    login_form.connect("user-authenticated", user_logged_in_callback)

    login_form.username = "username"
    login_form.password = "password"
    login_form.username_enter()

    process_gtk_events()

    controller_mocking_successful_login.login.assert_called_once()


def test_login_form_authenticates_user_when_pressing_enter_on_password_field(
        controller_mocking_successful_login
):
    login_form = LoginForm(
        controller=controller_mocking_successful_login,
        notifications=Mock(),
        overlay_widget=Mock()
    )
    user_logged_in_callback = Mock()
    login_form.connect("user-authenticated", user_logged_in_callback)

    login_form.username = "username"
    login_form.password = "password"
    login_form.password_enter()

    process_gtk_events()

    controller_mocking_successful_login.login.assert_called_once()


def test_login_form_does_not_authenticate_user_when_pressing_enter_on_username_field_with_missing_username(
        controller_mocking_successful_login
):
    login_form = LoginForm(
        controller=controller_mocking_successful_login,
        notifications=Mock(),
        overlay_widget=Mock()
    )
    user_logged_in_callback = Mock()
    login_form.connect("user-authenticated", user_logged_in_callback)

    login_form.username = ""
    login_form.password = "password"
    login_form.password_enter()

    process_gtk_events()

    controller_mocking_successful_login.login.assert_not_called()


def test_login_form_does_not_authenticate_user_when_pressing_enter_on_username_field_with_missing_password(
        controller_mocking_successful_login
):
    login_form = LoginForm(
        controller=controller_mocking_successful_login,
        notifications=Mock(),
        overlay_widget=Mock()
    )
    user_logged_in_callback = Mock()
    login_form.connect("user-authenticated", user_logged_in_callback)

    login_form.username = "username"
    login_form.password = ""
    login_form.password_enter()

    process_gtk_events()

    controller_mocking_successful_login.login.assert_not_called()


@pytest.fixture
def controller_mocking_invalid_username():
    controller_mock = Mock()

    login_result_future = Future()
    login_result_future.set_exception(
        ValueError("Invalid username")
    )
    controller_mock.login.return_value = login_result_future

    return controller_mock


def test_login_form_shows_error_when_submitting_an_invalid_username(
        controller_mocking_invalid_username
):
    notifications_mock = Mock()

    login_form = LoginForm(
        controller=controller_mocking_invalid_username,
        notifications=notifications_mock,
        overlay_widget=Mock()
    )
    login_form.username = "MockInvalidUsername"
    login_form.password = "MockPassword"
    login_form.submit_login()

    process_gtk_events()

    notifications_mock.show_error_message.assert_called_once_with(LoginForm.INVALID_USERNAME_MESSAGE)


@pytest.fixture
def controller_mocking_invalid_credentials():
    controller_mock = Mock()

    login_result_future = Future()
    login_result_future.set_result(
        LoginResult(success=False, authenticated=False, twofa_required=False)
    )
    controller_mock.login.return_value = login_result_future

    return controller_mock


def test_login_form_shows_error_when_submitting_wrong_credentials(
        controller_mocking_invalid_credentials
):
    notifications_mock = Mock()

    login_form = LoginForm(
        controller=controller_mocking_invalid_credentials,
        notifications=notifications_mock,
        overlay_widget=Mock()
    )
    login_form.username = "MockUser"
    login_form.password = "MockPassword"
    login_form.submit_login()

    process_gtk_events()

    notifications_mock.show_error_message.assert_called_once_with(LoginForm.INCORRECT_CREDENTIALS_MESSAGE)


def test_login_form_overlay_widget_is_displayed_when_submitting_form_and_authentication_is_sucessfull(
    controller_mocking_successful_login
):
    overlay_widget_mock = Mock()
    
    login_form = LoginForm(
        controller=controller_mocking_successful_login,
        notifications=Mock(),
        overlay_widget=overlay_widget_mock
    )
    user_logged_in_callback = Mock()
    login_form.connect("user-authenticated", user_logged_in_callback)

    login_form.username = "username"
    login_form.password = "password"

    login_form.username = "username"
    login_form.password = "password"
    login_form.submit_login()

    widget = overlay_widget_mock.show.call_args[0][0]
    overlay_widget_mock.show.assert_called_once()
    assert widget.get_label() == login_form.LOGGING_IN_MESSAGE

    process_gtk_events()

    overlay_widget_mock.hide.assert_called_once()


def test_login_form_overlay_widget_is_hidden_when_submitting_form_with_wrong_credentials(
        controller_mocking_invalid_credentials
):
    overlay_widget_mock = Mock()

    login_form = LoginForm(
        controller=controller_mocking_invalid_credentials,
        notifications=Mock(),
        overlay_widget=overlay_widget_mock
    )
    login_form.username = "MockUser"
    login_form.password = "MockPassword"
    login_form.submit_login()

    widget = overlay_widget_mock.show.call_args[0][0]
    overlay_widget_mock.show.assert_called_once()
    assert widget.get_label() == login_form.LOGGING_IN_MESSAGE


    process_gtk_events()

    overlay_widget_mock.hide.assert_called_once()


CAPTCHA_URL = "https://verify.proton.me/?methods=captcha&token={token}"
VERIFICATION_URL = "https://verify.proton.me/?methods=ownership-email,ownership-sms&token={token}"


def _resolved(result=None, exception=None) -> Future:
    future = Future()
    if exception:
        future.set_exception(exception)
    else:
        future.set_result(result)
    return future


def _human_verification_required(verification, authenticated=False) -> Future:
    return _resolved(LoginResult(
        success=False, authenticated=authenticated, twofa_required=False,
        human_verification_required=True, human_verification=verification,
    ))


CAPTCHA = BrowserHumanVerification(CAPTCHA_URL.format(token="hv-token"), "hv-token", "captcha")
VERIFY = BrowserHumanVerification(
    VERIFICATION_URL.format(token="hv-token"), "hv-token", "ownership-email,ownership-sms"
)


def _captcha_required() -> Future:
    return _human_verification_required(CAPTCHA)


def _held() -> Future:
    """Signed in, but held by the API until the user verifies it's them."""
    return _human_verification_required(VERIFY, authenticated=True)


def _rejected(authenticated=False) -> Future:
    return _human_verification_required(None, authenticated=authenticated)


AUTHENTICATED = LoginResult(success=True, authenticated=True, twofa_required=False)


def _controller(user_logged_in=False):
    controller = Mock()
    controller.user_logged_in = user_logged_in
    controller.logout.return_value = _resolved()
    return controller


def _submit(controller, notifications, overlay_widget=None) -> LoginForm:
    login_form = LoginForm(
        controller=controller,
        notifications=notifications,
        overlay_widget=overlay_widget or Mock(),
    )
    login_form.username = "username"
    login_form.password = "password"
    login_form.submit_login()
    process_gtk_events()
    return login_form


def _dialog(login_form: LoginForm) -> HumanVerificationDialog:
    return login_form._human_verification_dialog  # pylint: disable=protected-access


def _close_dialog(login_form: LoginForm, response: Gtk.ResponseType):
    _dialog(login_form).response(response)
    process_gtk_events()


def test_login_form_asks_for_a_human_verification_in_the_browser():
    controller, notifications = _controller(), Mock()
    controller.login.side_effect = [_captcha_required()]

    login_form = _submit(controller, notifications)

    dialog = _dialog(login_form)
    assert dialog.props.text == HumanVerificationDialog.TITLE
    # The link is escaped for the dialog's markup.
    escaped_url = "https://verify.proton.me/?methods=captcha&amp;token=hv-token"
    assert f'href="{escaped_url}"' in dialog.props.secondary_text
    assert dialog.get_widget_for_response(Gtk.ResponseType.CANCEL) is not None
    assert dialog.get_widget_for_response(Gtk.ResponseType.OK) is not None
    notifications.show_error_dialog.assert_not_called()
    notifications.show_error_message.assert_not_called()


def test_continuing_a_captcha_signs_in_again_with_it():
    controller, notifications = _controller(), Mock()
    controller.login.side_effect = [_captcha_required(), _resolved(AUTHENTICATED)]
    authenticated = Mock()
    login_form = _submit(controller, notifications)
    login_form.connect("user-authenticated", authenticated)

    _close_dialog(login_form, Gtk.ResponseType.OK)

    controller.login.assert_called_with("username", "password", human_verification=CAPTCHA)
    controller.submit_human_verification.assert_not_called()
    authenticated.assert_called_once_with(login_form, False)
    assert _dialog(login_form) is None


def test_continuing_a_held_sign_in_submits_the_verification_alone():
    controller, notifications = _controller(user_logged_in=True), Mock()
    controller.login.side_effect = [_held()]
    controller.submit_human_verification.return_value = _resolved(AUTHENTICATED)
    authenticated = Mock()
    login_form = _submit(controller, notifications)
    login_form.connect("user-authenticated", authenticated)

    _close_dialog(login_form, Gtk.ResponseType.OK)

    controller.submit_human_verification.assert_called_once_with(VERIFY)
    assert controller.login.call_count == 1
    authenticated.assert_called_once_with(login_form, False)


def test_a_rejected_verification_fails_the_sign_in():
    controller, notifications = _controller(), Mock()
    controller.login.side_effect = [_captcha_required(), _rejected()]
    login_error = Mock()
    login_form = _submit(controller, notifications)
    login_form.connect("login-error", login_error)

    _close_dialog(login_form, Gtk.ResponseType.OK)

    # No new verification: the user signs in again.
    assert _dialog(login_form) is None
    notifications.show_error_message.assert_called_once_with(
        LoginForm.HUMAN_VERIFICATION_FAILED_MESSAGE
    )
    assert (login_form.username, login_form.password) == ("username", "")
    login_error.assert_called_once()
    controller.logout.assert_not_called()


def test_cancelling_stops_signing_in_without_logging_out_when_not_signed_in():
    controller, notifications = _controller(), Mock()
    controller.login.side_effect = [_captcha_required()]
    login_error = Mock()
    login_form = _submit(controller, notifications)
    login_form.connect("login-error", login_error)

    _close_dialog(login_form, Gtk.ResponseType.CANCEL)

    assert controller.login.call_count == 1
    controller.logout.assert_not_called()
    login_error.assert_called_once()


@pytest.mark.parametrize("response, failure", [
    (Gtk.ResponseType.CANCEL, None),
    (Gtk.ResponseType.OK, LoginForm.HUMAN_VERIFICATION_FAILED_MESSAGE),
])
def test_a_held_sign_in_is_logged_out_before_the_form_is_usable_again(response, failure):
    controller, notifications, overlay_widget = _controller(user_logged_in=True), Mock(), Mock()
    logout = Future()
    controller.logout.return_value = logout
    controller.login.side_effect = [_held()]
    controller.submit_human_verification.return_value = _rejected(authenticated=True)
    login_error = Mock()
    login_form = _submit(controller, notifications, overlay_widget)
    login_form.connect("login-error", login_error)

    _close_dialog(login_form, response)

    controller.logout.assert_called_once_with()
    login_error.assert_not_called()
    assert overlay_widget.method_calls[-1][0] == "show"

    logout.set_result(None)
    process_gtk_events()

    login_error.assert_called_once()
    assert overlay_widget.method_calls[-1][0] == "hide"
    if failure:
        notifications.show_error_message.assert_called_once_with(failure)


def test_an_unexpected_sign_in_error_does_not_log_out():
    controller = _controller()
    login_form = LoginForm(controller=controller, notifications=Mock(), overlay_widget=Mock())
    error = RuntimeError("The API is unreachable")

    with pytest.raises(RuntimeError):
        login_form._on_login_result(_resolved(exception=error))  # pylint: disable=protected-access

    controller.logout.assert_not_called()


def test_a_held_sign_in_is_logged_out_when_its_verification_cannot_be_sent():
    controller, overlay_widget = _controller(user_logged_in=True), Mock()
    logout = Future()
    controller.logout.return_value = logout
    login_error = Mock()
    login_form = LoginForm(
        controller=controller, notifications=Mock(), overlay_widget=overlay_widget
    )
    login_form.connect("login-error", login_error)

    with pytest.raises(RuntimeError):
        login_form._on_login_result(  # pylint: disable=protected-access
            _resolved(exception=RuntimeError("The API is unreachable")),
            releasing_held_sign_in=True
        )

    controller.logout.assert_called_once_with()
    assert overlay_widget.method_calls[-1][0] == "show"

    logout.set_result(None)
    process_gtk_events()

    login_error.assert_called_once()
    assert overlay_widget.method_calls[-1][0] == "hide"


def test_each_verification_the_api_asks_for_gets_its_own_dialog():
    controller, notifications = _controller(), Mock()
    # A CAPTCHA, then a code sent to the recovery email once signed in.
    controller.login.side_effect = [_captcha_required(), _held()]

    login_form = _submit(controller, notifications)
    _close_dialog(login_form, Gtk.ResponseType.OK)

    assert _dialog(login_form).verification == VERIFY


def test_resetting_the_form_closes_the_verification_dialog():
    controller = _controller()
    controller.login.side_effect = [_captcha_required()]
    login_form = _submit(controller, Mock())

    login_form.reset()

    assert _dialog(login_form) is None


def test_the_dialog_escapes_its_translated_text(monkeypatch):
    monkeypatch.setattr(
        HumanVerificationDialog, "MESSAGE", "Tom & Jerry: {open_verification}"
    )

    dialog = HumanVerificationDialog(None, CAPTCHA)

    assert dialog.props.secondary_text.startswith("Tom &amp; Jerry: <a href=")
