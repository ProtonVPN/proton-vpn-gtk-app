from unittest.mock import Mock, patch
import pytest

from proton.vpn.session.human_verification import BrowserHumanVerification
from proton.vpn.app.gtk.controller import Controller
from proton.vpn.core.connection_request import ConnectionRequest
from proton.vpn.session.dataclasses import NPSSurveyResponse
from proton.vpn.session.exceptions import ServerNotFoundError
from proton.vpn.session.servers import LogicalServer, ServerList, TierEnum


MockOpenVPNTCP = Mock(name="MockOpenVPNTCP")
MockOpenVPNTCP.protocol = "openvpn-tcp"
MockOpenVPNTCP.ui_protocol = "OpenVPN (TCP)"
MockOpenVPNUDP = Mock(name="MockOpenVPNUDP")
MockOpenVPNUDP.protocol = "openvpn-udp"
MockOpenVPNUDP.ui_protocol = "OpenVPN (UDP)"
MockWireGuard = Mock(name="MockWireGuard")
MockWireGuard.protocol = "wireguard"
MockWireGuard.ui_protocol = "WireGuard"


@pytest.mark.parametrize(
    "connect_at_app_startup_value, app_start_on_login_widget, method_name, call_arg",
    [
        ("FASTEST", True, "connect_to_fastest_server", None),
        ("PT", False,  "connect_to_country", None),
        ("PT#1", True,  "connect_to_server", "PT#1"),
        ("PT", True,  "connect_to_country", "PT"),
    ]
)
def test_autoconnect_feature(
    connect_at_app_startup_value, app_start_on_login_widget,
    method_name, call_arg
):
    app_configuration_mock = Mock()
    app_configuration_mock.connect_at_app_startup = connect_at_app_startup_value

    api_mock = Mock()
    api_mock.refresher.feature_flags.get.return_value = False

    controller = Controller(
        executor=Mock(),
        exception_handler=Mock(),
        api=api_mock,
        vpn_reconnector=Mock(),
        app_config=app_configuration_mock
    )

    with patch.object(controller, method_name) as mock_method:
        controller.autoconnect()

        if call_arg:
            mock_method.assert_called_once_with(call_arg) 
        else:
            mock_method.assert_called_once()


@pytest.mark.parametrize("connect, api_method, args", [
    (lambda controller: controller.connect_to_country("US"), "connect_to_country", ("US",)),
    (lambda controller: controller.connect_to_fastest_server(), "connect_to_fastest_server", ()),
    (lambda controller: controller.connect_to_server("US#1"), "connect_to_server", ("US#1",)),
])
def test_connections_are_started_by_the_api(connect, api_method, args):
    mock_executor = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=mock_api,
        vpn_connector=Mock(),
        vpn_reconnector=Mock(),
        app_config=Mock()
    )

    future = connect(controller)

    assert mock_executor.submit.call_args.args == (getattr(mock_api, api_method), *args)
    assert future is mock_executor.submit.return_value


def _server(server_id, exit_country="US", tier=TierEnum.FREE, score=1.0, features=0):
    return LogicalServer({
        "ID": server_id,
        "Name": f"{exit_country}#{server_id}",
        "Status": 1,
        "Servers": [{"Status": 1}],
        "Score": score,
        "Tier": int(tier),
        "ExitCountry": exit_country,
        "City": "City",
        "Features": features,
    })


def _controller_with_servers(servers, current_server_id, user_tier=TierEnum.FREE):
    mock_api = Mock()
    mock_api.server_list = ServerList(user_tier=user_tier, logicals=servers)
    mock_executor = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=mock_api,
        vpn_connector=Mock(current_server_id=current_server_id),
        vpn_reconnector=Mock(),
        app_config=Mock()
    )

    def servers_connected_to():
        """Names of the servers connected to through api.connect_to_server, in order."""
        return [
            submitted.args[1] for submitted in mock_executor.submit.call_args_list
            if submitted.args[0] is mock_api.connect_to_server
        ]

    return controller, servers_connected_to


def test_connect_to_random_server_picks_within_the_given_country():
    current_server = _server("1", exit_country="CA")
    other_server_in_country = _server("2", exit_country="CA")
    server_in_other_country = _server("3", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, other_server_in_country, server_in_other_country],
        current_server_id=current_server.id
    )

    controller.connect_to_random_server(from_country="CA")

    assert servers_connected_to() == [other_server_in_country.name]


def test_connect_to_random_server_picks_from_any_country_when_from_country_is_none():
    current_server = _server("1", exit_country="CA")
    server_in_other_country = _server("2", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, server_in_other_country], current_server_id=current_server.id
    )

    controller.connect_to_random_server(from_country=None)

    assert servers_connected_to() == [server_in_other_country.name]


def test_connect_to_random_server_returns_the_current_server_when_it_is_the_only_one_available():
    only_server = _server("1", exit_country="CA")
    controller, servers_connected_to = _controller_with_servers(
        [only_server], current_server_id=only_server.id
    )

    controller.connect_to_random_server(from_country="CA")

    assert servers_connected_to() == [only_server.name]


def test_connect_to_random_server_never_returns_a_server_above_the_user_tier():
    current_server = _server("1", exit_country="CA", tier=TierEnum.FREE)
    paid_server = _server("2", exit_country="CA", tier=TierEnum.PLUS)
    controller, servers_connected_to = _controller_with_servers(
        [current_server, paid_server], current_server_id=current_server.id, user_tier=TierEnum.FREE
    )

    controller.connect_to_random_server(from_country="CA")

    assert servers_connected_to() == [current_server.name]


def test_connect_to_random_server_raises_when_no_server_is_available():
    controller, _ = _controller_with_servers(
        [_server("1", exit_country="FR")], current_server_id="1"
    )

    with pytest.raises(ServerNotFoundError):
        controller.connect_to_random_server(from_country="CA")


def test_change_server_uses_the_country_of_the_last_country_connection():
    current_server = _server("1", exit_country="CA")
    other_server_in_country = _server("2", exit_country="CA")
    server_in_other_country = _server("3", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, other_server_in_country, server_in_other_country],
        current_server_id=current_server.id
    )
    controller.connect_to_country("CA")

    controller.change_server()

    assert servers_connected_to() == [other_server_in_country.name]


def test_change_server_uses_any_country_after_connecting_to_the_fastest_server():
    current_server = _server("1", exit_country="CA")
    server_in_other_country = _server("2", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, server_in_other_country], current_server_id=current_server.id
    )
    controller.connect_to_fastest_server()

    controller.change_server()

    assert servers_connected_to() == [server_in_other_country.name]


def test_change_server_uses_any_country_when_no_connection_was_requested_yet():
    current_server = _server("1", exit_country="CA")
    server_in_other_country = _server("2", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, server_in_other_country], current_server_id=current_server.id
    )

    controller.change_server()

    assert servers_connected_to() == [server_in_other_country.name]


def test_change_server_keeps_the_scope_of_the_last_requested_connection_across_repeated_changes():
    current_server = _server("1", exit_country="CA")
    other_server_in_country = _server("2", exit_country="CA")
    server_in_other_country = _server("3", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, other_server_in_country, server_in_other_country],
        current_server_id=current_server.id
    )
    controller.connect_to_country("CA")

    controller.change_server()
    controller.change_server()

    assert servers_connected_to() == [other_server_in_country.name, other_server_in_country.name]


def test_change_server_keeps_the_country_after_connecting_through_a_request():
    current_server = _server("1", exit_country="CA")
    other_server_in_country = _server("2", exit_country="CA")
    server_in_other_country = _server("3", exit_country="US")
    controller, servers_connected_to = _controller_with_servers(
        [current_server, other_server_in_country, server_in_other_country],
        current_server_id=current_server.id
    )
    controller.connect_to_country("CA")
    controller.connect(ConnectionRequest(server_name=server_in_other_country.name))

    controller.change_server()

    assert servers_connected_to() == [other_server_in_country.name]


def test_submit_nps_survey_response_delegates_to_api():
    mock_executor = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=mock_api,
        vpn_reconnector=Mock(),
        app_config=Mock()
    )
    nps_response = Mock(NPSSurveyResponse)

    controller.submit_nps_survey_response(nps_response)

    mock_executor.submit.assert_called_once_with(mock_api.submit_nps_response, nps_response)


def test_load_recents_delegates_to_api():
    mock_executor = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=mock_api,
        vpn_reconnector=Mock(),
        app_config=Mock()
    )

    future = controller.load_recents()

    mock_executor.submit.assert_called_once_with(mock_api.load_recents)
    assert future is mock_executor.submit.return_value


def test_set_notification_seen_delegates_to_api():
    mock_api = Mock()
    controller = Controller(
        executor=Mock(),
        exception_handler=Mock(),
        api=mock_api,
        vpn_reconnector=Mock(),
        app_config=Mock()
    )

    controller.set_notification_seen("survey-123")

    mock_api.set_notification_seen.assert_called_once_with("survey-123")


def test_turn_off_kill_switch_as_admin_runs_the_kill_switch_disabler_on_the_executor():
    mock_executor = Mock()
    mock_disabler = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=Mock(),
        vpn_reconnector=Mock(),
        app_config=Mock(),
        kill_switch_disabler=mock_disabler,
    )

    future = controller.turn_off_kill_switch_as_admin()

    mock_executor.submit.assert_called_once_with(mock_disabler.disable)
    assert future is mock_executor.submit.return_value


def test_reconnect_delegates_to_the_reconnector():
    mock_reconnector = Mock()
    mock_reconnector.reconnect_now.return_value = True
    controller = Controller(
        executor=Mock(),
        exception_handler=Mock(),
        api=Mock(),
        vpn_reconnector=mock_reconnector,
        app_config=Mock()
    )

    assert controller.reconnect()

    mock_reconnector.reconnect_now.assert_called_once_with()


@patch("proton.vpn.app.gtk.controller.Controller.get_settings")
def test_get_available_protocols_returns_list_of_protocols_which_includes_wireguard_when_feature_flag_is_disabled_and_selected_protocol_is_wireguard(mock_get_settings):
    mock_connector = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=Mock(),
        exception_handler=Mock(),
        api=Mock(),
        vpn_reconnector=Mock(),
        app_config=Mock(),
        vpn_connector=mock_connector
    )
    mock_get_settings.return_value.protocol = MockWireGuard.protocol
    mock_api.refresher.feature_flags.get.return_value = False
    mock_connector.iter_available_protocols.return_value = [MockOpenVPNUDP, MockOpenVPNTCP, MockWireGuard]
    protocols = controller.get_available_protocols("generic")
    assert MockWireGuard in protocols


@patch("proton.vpn.app.gtk.controller.Controller.get_settings")
def test_get_available_protocols_returns_list_of_protocols_which_includes_wireguard_when_feature_flag_is_enabled_and_selected_protocol_is_openvpn(mock_get_settings):
    mock_connector = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=Mock(),
        exception_handler=Mock(),
        api=mock_api,
        vpn_reconnector=Mock(),
        app_config=Mock(),
        vpn_connector=mock_connector
    )
    mock_get_settings.return_value.protocol = MockOpenVPNTCP.protocol
    mock_api.refresher.feature_flags.get.return_value = True
    mock_connector.iter_available_protocols.return_value = [MockOpenVPNUDP, MockOpenVPNTCP, MockWireGuard]
    protocols = controller.get_available_protocols("generic")
    assert MockWireGuard in protocols


def _controller(flag_enabled=False, user_tier=TierEnum.FREE, app_config=None):
    api_mock = Mock()
    api_mock.refresher.feature_flags.get.return_value = flag_enabled
    api_mock.user_tier = user_tier
    return Controller(
        executor=Mock(),
        exception_handler=Mock(),
        api=api_mock,
        vpn_reconnector=Mock(),
        app_config=app_config if app_config is not None else Mock()
    )


@pytest.mark.parametrize(
    "flag_enabled, user_tier, expected",
    [
        (True, TierEnum.FREE, True),
        (True, TierEnum.PLUS, False),
        (False, TierEnum.FREE, False),
    ]
)
def test_server_selection_requires_upgrade_combines_the_flag_and_the_user_tier(
    flag_enabled, user_tier, expected
):
    controller = _controller(flag_enabled=flag_enabled, user_tier=user_tier)

    assert controller.server_selection_requires_upgrade is expected


@pytest.mark.parametrize("target", ["FASTEST", "PT", "PT#1"])
def test_connect_at_app_startup_returns_none_when_upgrade_is_required(target):
    controller = _controller(
        flag_enabled=True, user_tier=TierEnum.FREE,
        app_config=Mock(connect_at_app_startup=target)
    )

    assert controller.connect_at_app_startup is None


@pytest.mark.parametrize("target", ["FASTEST", "PT", "PT#1"])
def test_connect_at_app_startup_returns_the_target_unchanged_when_upgrade_is_not_required(target):
    controller = _controller(
        flag_enabled=False, user_tier=TierEnum.FREE,
        app_config=Mock(connect_at_app_startup=target)
    )

    assert controller.connect_at_app_startup == target


def test_tray_pinned_servers_returns_none_when_upgrade_is_required():
    controller = _controller(
        flag_enabled=True, user_tier=TierEnum.FREE,
        app_config=Mock(tray_pinned_servers=["PT", "NL#1"])
    )

    assert controller.tray_pinned_servers is None


@pytest.mark.parametrize("pinned_servers", [None, [], ["PT", "NL#1"]])
def test_tray_pinned_servers_returns_pinned_servers_unchanged_when_upgrade_is_not_required(
    pinned_servers
):
    controller = _controller(
        flag_enabled=False, user_tier=TierEnum.FREE,
        app_config=Mock(tray_pinned_servers=pinned_servers)
    )

    assert controller.tray_pinned_servers == pinned_servers


def _recents_controller():
    executor_mock = Mock()
    controller = Controller(
        executor=executor_mock,
        exception_handler=Mock(),
        api=Mock(),
        vpn_connector=Mock(),
        vpn_reconnector=Mock(),
        app_config=Mock(),
    )
    return controller, executor_mock


@pytest.mark.parametrize("record_recent", [True, False])
def test_connect_submits_the_request_to_the_api(record_recent):
    executor_mock, api_mock = Mock(), Mock()
    controller = Controller(
        executor=executor_mock, exception_handler=Mock(), api=api_mock,
        vpn_connector=Mock(), vpn_reconnector=Mock(), app_config=Mock(),
    )
    request = ConnectionRequest(server_name="CH#12")

    controller.connect(request, record_recent=record_recent)

    executor_mock.submit.assert_called_once_with(
        api_mock.connect, request, record_recent=record_recent
    )


@pytest.mark.parametrize("connect", [
    lambda controller: controller.connect_to_country("DE", record_recent=True),
    lambda controller: controller.connect_to_fastest_server(record_recent=True),
])
def test_connections_asked_to_be_recorded_are_recorded_by_the_api(connect):
    controller, executor_mock = _recents_controller()

    connect(controller)

    assert executor_mock.submit.call_args.kwargs == {"record_recent": True}


@pytest.mark.parametrize("connect", [
    lambda controller: controller.connect_to_country("DE"),
    lambda controller: controller.connect_to_fastest_server(),
    lambda controller: controller.connect_from_tray("DE"),
])
def test_connections_not_asked_to_be_recorded_are_not_recorded_by_the_api(connect):
    controller, executor_mock = _recents_controller()

    connect(controller)

    assert executor_mock.submit.call_args.kwargs == {"record_recent": False}


def test_login_passes_the_human_verification_to_the_api():
    mock_executor = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=mock_api,
        vpn_reconnector=Mock(),
        app_config=Mock()
    )
    verification = BrowserHumanVerification("https://verify.proton.me/", "hv-token", "captcha")

    controller.login("username", "password", human_verification=verification)

    mock_executor.submit.assert_called_once_with(
        mock_api.login, "username", "password", human_verification=verification
    )


def test_submit_human_verification_passes_it_to_the_api():
    mock_executor = Mock()
    mock_api = Mock()
    controller = Controller(
        executor=mock_executor,
        exception_handler=Mock(),
        api=mock_api,
        vpn_reconnector=Mock(),
        app_config=Mock()
    )
    verification = BrowserHumanVerification(
        "https://verify.proton.me/", "hv-token", "ownership-email,ownership-sms"
    )

    controller.submit_human_verification(verification)

    mock_executor.submit.assert_called_once_with(mock_api.submit_human_verification, verification)
